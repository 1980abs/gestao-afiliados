"""Banco de dados do sistema.

Usa SQLite local por padrão (arquivo dados/afiliados.db).
Se existir DATABASE_URL (variável de ambiente ou secrets do Streamlit),
usa esse banco (ex.: PostgreSQL gratuito do Supabase/Neon) — recomendado
quando o sistema estiver publicado na internet.
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

import pandas as pd
from sqlalchemy import (
    Column, DateTime, Float, Integer, MetaData, String, Table, Text,
    UniqueConstraint, bindparam, create_engine, delete, func, insert, select,
    update,
)

BASE_DIR = Path(__file__).resolve().parent.parent
metadata = MetaData()

importacoes = Table(
    "importacoes", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("base", String(30), nullable=False),
    Column("arquivo", String(255)),
    Column("data", DateTime, nullable=False),
    Column("linhas", Integer, default=0),
    Column("novos", Integer, default=0),
    Column("atualizados", Integer, default=0),
    Column("sem_correspondencia", Integer, default=0),
    Column("detalhes", Text),
)

afiliados = Table(
    "afiliados", metadata,
    Column("login", String(255), primary_key=True),
    Column("nome", Text),
    Column("email", Text),
    Column("telefone", Text),
    Column("data_cadastro", String(10)),
    Column("segmento", Text),
    Column("extras", Text),
    Column("criado_em", DateTime),
    Column("atualizado_em", DateTime),
    Column("import_id", Integer),
)

historico = Table(
    "afiliados_historico", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("login", String(255), index=True),
    Column("campo", String(120)),
    Column("valor_anterior", Text),
    Column("valor_novo", Text),
    Column("data", DateTime),
    Column("import_id", Integer),
)

conexoes = Table(
    "conexoes", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("login", String(255), nullable=False),
    Column("campanha", String(500), nullable=False),
    Column("status", String(20), nullable=False, default="conectada"),
    Column("status_origem", Text),
    Column("data_conexao", String(10)),
    Column("primeira_vez", DateTime),
    Column("ultima_vez", DateTime),
    Column("desconectada_em", DateTime),
    Column("import_id", Integer),
    UniqueConstraint("login", "campanha", name="uq_conexao"),
)

estatisticas = Table(
    "estatisticas", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("login", String(255), nullable=False),
    Column("campanha", String(500), nullable=False),
    Column("data_inicio", String(10), nullable=False),
    Column("data_fim", String(10), nullable=False),
    Column("cliques", Float, default=0),
    Column("leads", Float, default=0),
    Column("vendas", Float, default=0),
    Column("conversoes", Float, default=0),
    Column("receita", Float, default=0),
    Column("import_id", Integer),
    Column("atualizado_em", DateTime),
    UniqueConstraint("login", "campanha", "data_inicio", "data_fim", name="uq_estat"),
)

CAMPOS_AF = ["nome", "email", "telefone", "data_cadastro", "segmento"]
NOMES_BASES = {
    "afiliados": "Meus Afiliados",
    "conexoes": "Campanhas Conectadas",
    "estatisticas": "Estatísticas",
}


# --------------------------------------------------------------------------- conexão
def _url_banco() -> str:
    url = os.environ.get("DATABASE_URL")
    try:
        import streamlit as st
        url = st.secrets.get("DATABASE_URL", url)
    except Exception:
        pass
    if url:
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+psycopg2://", 1)
        elif url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+psycopg2://", 1)
        return url
    pasta = BASE_DIR / "dados"
    pasta.mkdir(exist_ok=True)
    return f"sqlite:///{pasta / 'afiliados.db'}"


def get_engine(url: str | None = None):
    eng = create_engine(url or _url_banco(), pool_pre_ping=True)
    metadata.create_all(eng)
    return eng


def tipo_banco(eng) -> str:
    return "PostgreSQL (online)" if eng.dialect.name == "postgresql" else "SQLite (arquivo local)"


def _chunks(lista, n=500):
    for i in range(0, len(lista), n):
        yield lista[i:i + n]


def _upsert(conn, table, rows, chaves, colunas_update):
    if not rows:
        return
    if conn.engine.dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert as ins
    else:
        from sqlalchemy.dialects.sqlite import insert as ins
    for parte in _chunks(rows, 400):
        stmt = ins(table).values(parte)
        stmt = stmt.on_conflict_do_update(
            index_elements=chaves,
            set_={c: stmt.excluded[c] for c in colunas_update},
        )
        conn.execute(stmt)


def _vazio(v) -> bool:
    if v is None:
        return True
    if isinstance(v, float) and pd.isna(v):
        return True
    return str(v).strip() == ""


def _registrar_importacao(conn, base, arquivo, linhas, novos, atualizados, sem_corr, detalhes):
    res = conn.execute(insert(importacoes).values(
        base=base, arquivo=arquivo, data=datetime.now(), linhas=int(linhas),
        novos=int(novos), atualizados=int(atualizados),
        sem_correspondencia=int(sem_corr),
        detalhes=json.dumps(detalhes, ensure_ascii=False, default=str),
    ))
    return res.inserted_primary_key[0]


# --------------------------------------------------------------------------- leitura
def ler(eng, tabela: str) -> pd.DataFrame:
    t = metadata.tables[tabela]
    with eng.connect() as conn:
        return pd.read_sql(select(t), conn)


def versao(eng) -> str:
    """Muda sempre que houver importação ou limpeza — usado para atualizar o cache."""
    with eng.connect() as conn:
        mx = conn.execute(select(func.max(importacoes.c.id))).scalar() or 0
        n = conn.execute(select(func.count()).select_from(importacoes)).scalar() or 0
        na = conn.execute(select(func.count()).select_from(afiliados)).scalar() or 0
        nc = conn.execute(select(func.count()).select_from(conexoes)).scalar() or 0
        ne = conn.execute(select(func.count()).select_from(estatisticas)).scalar() or 0
    return f"{mx}-{n}-{na}-{nc}-{ne}"


def periodo_estatisticas(eng):
    with eng.connect() as conn:
        return conn.execute(select(func.min(estatisticas.c.data_inicio), func.max(estatisticas.c.data_fim))).one()


def ultimas_atualizacoes(eng) -> dict:
    with eng.connect() as conn:
        rows = conn.execute(
            select(importacoes.c.base, func.max(importacoes.c.data)).group_by(importacoes.c.base)
        ).all()
    return {b: d for b, d in rows}


# --------------------------------------------------------------------------- AFILIADOS
def comparar_afiliados(eng, novo: pd.DataFrame):
    """Compara a planilha com o banco sem gravar nada (usado na prévia e na gravação)."""
    exist = ler(eng, "afiliados")
    exist_idx = exist.set_index("login") if not exist.empty else pd.DataFrame()
    logins_exist = set(exist["login"]) if not exist.empty else set()

    novos = novo[~novo["login"].isin(logins_exist)].copy()
    comuns = novo[novo["login"].isin(logins_exist)]

    mudancas, updates = [], {}
    for r in comuns.to_dict("records"):
        old = exist_idx.loc[r["login"]]
        vals = {}
        for c in CAMPOS_AF:
            nv = r.get(c)
            if _vazio(nv):  # nunca apaga um dado existente com célula vazia
                continue
            ov = old[c]
            if _vazio(ov) or str(ov).strip() != str(nv).strip():
                vals[c] = nv
                mudancas.append({"login": r["login"], "campo": c,
                                 "valor_anterior": None if _vazio(ov) else str(ov),
                                 "valor_novo": str(nv)})
        # informações extras (demais colunas da planilha)
        ne = json.loads(r["extras"]) if not _vazio(r.get("extras")) else {}
        if ne:
            oe = json.loads(old["extras"]) if not _vazio(old["extras"]) else {}
            alterou = False
            for k, v in ne.items():
                if str(oe.get(k, "")) != str(v):
                    mudancas.append({"login": r["login"], "campo": f"extra: {k}",
                                     "valor_anterior": oe.get(k), "valor_novo": v})
                    alterou = True
            if alterou:
                oe.update(ne)
                vals["extras"] = json.dumps(oe, ensure_ascii=False, sort_keys=True)
        if vals:
            updates[r["login"]] = vals

    mud_df = pd.DataFrame(mudancas, columns=["login", "campo", "valor_anterior", "valor_novo"])
    iguais = len(comuns) - len(updates)
    return novos, mud_df, updates, iguais


def salvar_afiliados(eng, novo: pd.DataFrame, arquivo: str) -> dict:
    novos, mud, updates, iguais = comparar_afiliados(eng, novo)
    agora = datetime.now()
    with eng.begin() as conn:
        imp_id = _registrar_importacao(
            conn, "afiliados", arquivo, len(novo), len(novos), len(updates), 0,
            {"sem_alteracao": iguais},
        )
        linhas = []
        for r in novos.to_dict("records"):
            linhas.append({
                "login": r["login"], **{c: (None if _vazio(r.get(c)) else r.get(c)) for c in CAMPOS_AF},
                "extras": None if _vazio(r.get("extras")) else r["extras"],
                "criado_em": agora, "atualizado_em": agora, "import_id": imp_id,
            })
        for parte in _chunks(linhas):
            conn.execute(insert(afiliados), parte)
        for login, vals in updates.items():
            conn.execute(update(afiliados).where(afiliados.c.login == login)
                         .values(**vals, atualizado_em=agora, import_id=imp_id))
        hist = [{"login": l, "campo": "(novo cadastro)", "valor_anterior": None,
                 "valor_novo": "afiliado incluído", "data": agora, "import_id": imp_id}
                for l in novos["login"]]
        hist += [{**m, "valor_anterior": None if _vazio(m["valor_anterior"]) else str(m["valor_anterior"]),
                  "valor_novo": str(m["valor_novo"]), "data": agora, "import_id": imp_id}
                 for m in mud.to_dict("records")]
        for parte in _chunks(hist):
            conn.execute(insert(historico), parte)
    return {"novos": len(novos), "atualizados": len(updates), "sem_alteracao": iguais}


# --------------------------------------------------------------------------- CONEXÕES
def _chave(df):
    return df["login"].astype(str) + "\x1f" + df["campanha"].astype(str)


def comparar_conexoes(eng, novo: pd.DataFrame, completo: bool):
    exist = ler(eng, "conexoes")
    af = ler(eng, "afiliados")
    novo = novo.copy()
    novo["_k"] = _chave(novo)
    if exist.empty:
        exist["_k"] = pd.Series(dtype=str)
    else:
        exist["_k"] = _chave(exist)
    chaves_exist = set(exist["_k"])
    novas = novo[~novo["_k"].isin(chaves_exist)]
    ja = exist[exist["_k"].isin(set(novo["_k"]))]
    reativadas = ja[ja["status"] != "conectada"]
    mantidas = ja[ja["status"] == "conectada"]
    if completo:
        desconectar = exist[(exist["status"] == "conectada") & (~exist["_k"].isin(set(novo["_k"])))]
    else:
        desconectar = exist.iloc[0:0]
    sem_cadastro = sorted(set(novo["login"]) - set(af["login"]))
    return {
        "novo": novo, "exist": exist, "novas": novas, "reativadas": reativadas,
        "mantidas": mantidas, "desconectar": desconectar, "sem_cadastro": sem_cadastro,
    }


def salvar_conexoes(eng, novo: pd.DataFrame, completo: bool, arquivo: str) -> dict:
    c = comparar_conexoes(eng, novo, completo)
    agora = datetime.now()
    with eng.begin() as conn:
        imp_id = _registrar_importacao(
            conn, "conexoes", arquivo, len(c["novo"]), len(c["novas"]),
            len(c["reativadas"]) + len(c["mantidas"]), len(c["sem_cadastro"]),
            {"modo": "completo" if completo else "parcial",
             "desconectadas": len(c["desconectar"]),
             "reativadas": len(c["reativadas"]),
             "logins_sem_cadastro": c["sem_cadastro"][:500]},
        )
        linhas = [{
            "login": r["login"], "campanha": r["campanha"], "status": "conectada",
            "status_origem": None if _vazio(r.get("status_origem")) else r["status_origem"],
            "data_conexao": None if _vazio(r.get("data_conexao")) else r["data_conexao"],
            "primeira_vez": agora, "ultima_vez": agora, "import_id": imp_id,
        } for r in c["novas"].to_dict("records")]
        for parte in _chunks(linhas):
            conn.execute(insert(conexoes), parte)

        ja = pd.concat([c["reativadas"], c["mantidas"]])
        if not ja.empty:
            info = c["novo"].drop_duplicates("_k").set_index("_k")
            params = []
            for r in ja.to_dict("records"):
                n = info.loc[r["_k"]]
                params.append({
                    "_id": int(r["id"]), "_uv": agora, "_imp": imp_id,
                    "_so": None if _vazio(n.get("status_origem")) else n.get("status_origem"),
                    "_dc": r["data_conexao"] if _vazio(n.get("data_conexao")) else n.get("data_conexao"),
                })
            stmt = (update(conexoes).where(conexoes.c.id == bindparam("_id"))
                    .values(status="conectada", ultima_vez=bindparam("_uv"),
                            desconectada_em=None, import_id=bindparam("_imp"),
                            status_origem=bindparam("_so"), data_conexao=bindparam("_dc")))
            for parte in _chunks(params):
                conn.execute(stmt, parte)

        ids = [int(i) for i in c["desconectar"]["id"]]
        for parte in _chunks(ids):
            conn.execute(update(conexoes).where(conexoes.c.id.in_(parte))
                         .values(status="desconectada", desconectada_em=agora))
    return {"novas": len(c["novas"]), "reativadas": len(c["reativadas"]),
            "mantidas": len(c["mantidas"]), "desconectadas": len(c["desconectar"]),
            "sem_cadastro": len(c["sem_cadastro"])}


# --------------------------------------------------------------------------- ESTATÍSTICAS
METRICAS = ["cliques", "leads", "vendas", "conversoes", "receita"]


def comparar_estatisticas(eng, novo: pd.DataFrame):
    exist = ler(eng, "estatisticas")
    af = ler(eng, "afiliados")
    con = ler(eng, "conexoes")
    k = ["login", "campanha", "data_inicio", "data_fim"]
    substituir = 0
    if not exist.empty:
        substituir = len(novo.merge(exist[k], on=k, how="inner"))
    sem_cadastro = sorted(set(novo["login"]) - set(af["login"]))
    pares_con = set(_chave(con[con["status"] == "conectada"])) if not con.empty else set()
    sem_conexao = novo[~_chave(novo).isin(pares_con)][["login", "campanha"]].drop_duplicates()
    return {"novos": len(novo) - substituir, "substituir": substituir,
            "sem_cadastro": sem_cadastro, "sem_conexao": sem_conexao}


def salvar_estatisticas(eng, novo: pd.DataFrame, arquivo: str) -> dict:
    c = comparar_estatisticas(eng, novo)
    agora = datetime.now()
    with eng.begin() as conn:
        imp_id = _registrar_importacao(
            conn, "estatisticas", arquivo, len(novo), c["novos"], c["substituir"],
            len(c["sem_cadastro"]),
            {"periodo": f"{novo['data_inicio'].min()} a {novo['data_fim'].max()}",
             "logins_sem_cadastro": c["sem_cadastro"][:500],
             "pares_sem_conexao": len(c["sem_conexao"])},
        )
        rows = []
        for r in novo.to_dict("records"):
            rows.append({**{x: r[x] for x in ["login", "campanha", "data_inicio", "data_fim"]},
                         **{m: float(r.get(m) or 0) for m in METRICAS},
                         "import_id": imp_id, "atualizado_em": agora})
        _upsert(conn, estatisticas, rows, ["login", "campanha", "data_inicio", "data_fim"],
                METRICAS + ["import_id", "atualizado_em"])
    return {"novos": c["novos"], "substituidos": c["substituir"],
            "sem_cadastro": len(c["sem_cadastro"])}


# --------------------------------------------------------------------------- manutenção
def limpar_base(eng, base: str):
    with eng.begin() as conn:
        if base == "afiliados":
            conn.execute(delete(historico))
            conn.execute(delete(afiliados))
        elif base == "conexoes":
            conn.execute(delete(conexoes))
        elif base == "estatisticas":
            conn.execute(delete(estatisticas))
        elif base == "tudo":
            for t in (historico, afiliados, conexoes, estatisticas, importacoes):
                conn.execute(delete(t))
            return
        conn.execute(delete(importacoes).where(importacoes.c.base == base))


def apagar_estatisticas_periodo(eng, ini: str, fim: str) -> int:
    with eng.begin() as conn:
        r = conn.execute(delete(estatisticas).where(
            (estatisticas.c.data_inicio >= ini) & (estatisticas.c.data_fim <= fim)))
        return r.rowcount
