"""Cruzamento das três bases e inteligência de oportunidades."""
from __future__ import annotations

import numpy as np
import pandas as pd

METRICAS = ["cliques", "leads", "vendas", "conversoes", "receita"]
SEM_SEG = "Sem segmento"

SIT_CONV = "Convertendo"
SIT_TRAF = "Tráfego sem conversão"
SIT_PARADO = "Conectado sem movimento"
SIT_SEM = "Sem campanhas"
ORDEM_SITUACOES = [SIT_CONV, SIT_TRAF, SIT_PARADO, SIT_SEM]

CA_CONV = "Convertendo"
CA_TRAF = "Tráfego sem conversão"
CA_PARADA = "Conectada sem movimento"


def filtrar_periodo(est: pd.DataFrame, ini: str | None, fim: str | None) -> pd.DataFrame:
    if est.empty or not ini or not fim:
        return est
    return est[(est["data_inicio"] <= fim) & (est["data_fim"] >= ini)]


def preparar_afiliados(af: pd.DataFrame) -> pd.DataFrame:
    af = af.copy()
    af["segmento"] = af["segmento"].fillna("").astype(str).str.strip().replace("", SEM_SEG)
    af["nome"] = af["nome"].fillna("")
    return af


def segmentos_explodidos(af: pd.DataFrame) -> pd.DataFrame:
    """Um afiliado pode ter mais de um segmento ("Finanças; Educação")."""
    s = af[["login", "segmento"]].copy()
    s["segmento"] = s["segmento"].str.split(r"\s*[;,]\s*")
    s = s.explode("segmento")
    s["segmento"] = s["segmento"].str.strip().replace("", SEM_SEG)
    return s.drop_duplicates()


# --------------------------------------------------------------------------- cruzamentos
def visao_campanha_afiliado(con: pd.DataFrame, est: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por afiliado × campanha: está conectada? está rodando? converte?"""
    c = con[con["status"] == "conectada"][["login", "campanha", "data_conexao"]].copy()
    c["conectada"] = True
    e = (est.groupby(["login", "campanha"], as_index=False)[METRICAS].sum()
         if not est.empty else pd.DataFrame(columns=["login", "campanha"] + METRICAS))
    ca = c.merge(e, on=["login", "campanha"], how="outer")
    ca["conectada"] = ca["conectada"].eq(True)
    for m in METRICAS:
        ca[m] = pd.to_numeric(ca[m], errors="coerce").fillna(0.0)
    ca["ativa"] = (ca["cliques"] > 0) | (ca["conversoes"] > 0)
    ca = ca[ca["conectada"] | ca["ativa"]].copy()
    ca["situacao"] = np.select(
        [ca["conversoes"] > 0, ca["cliques"] > 0], [CA_CONV, CA_TRAF], CA_PARADA)
    ca["taxa_conversao"] = np.where(ca["cliques"] > 0, ca["conversoes"] / ca["cliques"].where(ca["cliques"] > 0, 1), np.nan)
    return ca.reset_index(drop=True)


def resumo_afiliados(af: pd.DataFrame, ca: pd.DataFrame) -> pd.DataFrame:
    g = ca.groupby("login").agg(
        campanhas_conectadas=("conectada", "sum"),
        campanhas_ativas=("ativa", "sum"),
        campanhas_convertendo=("situacao", lambda s: int((s == CA_CONV).sum())),
        cliques=("cliques", "sum"), leads=("leads", "sum"), vendas=("vendas", "sum"),
        conversoes=("conversoes", "sum"), receita=("receita", "sum"),
    ).reset_index() if not ca.empty else pd.DataFrame(columns=[
        "login", "campanhas_conectadas", "campanhas_ativas", "campanhas_convertendo"] + METRICAS)
    r = af[["login", "nome", "email", "telefone", "segmento", "data_cadastro"]].merge(g, on="login", how="left")
    num = ["campanhas_conectadas", "campanhas_ativas", "campanhas_convertendo"] + METRICAS
    r[num] = r[num].apply(pd.to_numeric, errors="coerce").fillna(0)
    for c in ["campanhas_conectadas", "campanhas_ativas", "campanhas_convertendo"]:
        r[c] = r[c].astype(int)
    r["situacao"] = np.select(
        [r["conversoes"] > 0, r["cliques"] > 0, r["campanhas_conectadas"] > 0],
        [SIT_CONV, SIT_TRAF, SIT_PARADO], SIT_SEM)
    r["trafego"] = np.where(r["cliques"] > 0, "Com tráfego", "Sem tráfego")
    r["conversao"] = np.where(r["conversoes"] > 0, "Com conversões", "Sem conversões")
    r["taxa_conversao"] = np.where(r["cliques"] > 0, r["conversoes"] / r["cliques"].where(r["cliques"] > 0, 1), np.nan)
    return r


def resumo_campanhas(ca: pd.DataFrame, seg_ex: pd.DataFrame) -> pd.DataFrame:
    if ca.empty:
        return pd.DataFrame(columns=["campanha", "afiliados_conectados", "afiliados_ativos",
                                     "afiliados_convertendo", "conectados_sem_movimento"] + METRICAS)
    r = ca.groupby("campanha").agg(
        afiliados_conectados=("conectada", "sum"),
        afiliados_ativos=("ativa", "sum"),
        afiliados_convertendo=("situacao", lambda s: int((s == CA_CONV).sum())),
        conectados_sem_movimento=("situacao", lambda s: int((s == CA_PARADA).sum())),
        cliques=("cliques", "sum"), leads=("leads", "sum"), vendas=("vendas", "sum"),
        conversoes=("conversoes", "sum"), receita=("receita", "sum"),
    ).reset_index()
    r["taxa_conversao"] = np.where(r["cliques"] > 0, r["conversoes"] / r["cliques"].where(r["cliques"] > 0, 1), np.nan)
    # segmento onde a campanha é mais usada
    cs = ca[["login", "campanha"]].merge(seg_ex, on="login", how="left").fillna({"segmento": "Sem cadastro"})
    top = (cs.groupby(["campanha", "segmento"]).size().reset_index(name="n")
           .sort_values(["campanha", "n"], ascending=[True, False]).drop_duplicates("campanha"))
    r = r.merge(top[["campanha", "segmento"]].rename(columns={"segmento": "segmento_principal"}),
                on="campanha", how="left")
    return r.sort_values(["afiliados_conectados", "conversoes"], ascending=False).reset_index(drop=True)


def campanhas_por_segmento(ca: pd.DataFrame, seg_ex: pd.DataFrame) -> pd.DataFrame:
    if ca.empty:
        return pd.DataFrame(columns=["segmento", "campanha", "afiliados", "conversoes"])
    x = ca.merge(seg_ex, on="login", how="inner")
    return (x.groupby(["segmento", "campanha"])
            .agg(afiliados=("login", "nunique"), conectados=("conectada", "sum"),
                 ativos=("ativa", "sum"), conversoes=("conversoes", "sum"))
            .reset_index().sort_values(["segmento", "afiliados"], ascending=[True, False]))


# --------------------------------------------------------------------------- oportunidades
def oportunidades_segmento(seg_ex: pd.DataFrame, ca: pd.DataFrame, segmento: str) -> tuple[pd.DataFrame, int]:
    """Tabela "campanha × quantos trabalham × quantos ainda não trabalham" de um segmento."""
    logins = seg_ex.loc[seg_ex["segmento"] == segmento, "login"].unique()
    n = len(logins)
    sub = ca[ca["login"].isin(logins)]
    if sub.empty:
        return pd.DataFrame(columns=["campanha", "trabalham", "conectados", "ativos", "convertendo",
                                     "conversoes", "cliques", "receita", "nao_trabalham", "adesao"]), n
    t = sub.groupby("campanha").agg(
        trabalham=("login", "nunique"), conectados=("conectada", "sum"), ativos=("ativa", "sum"),
        convertendo=("situacao", lambda s: int((s == CA_CONV).sum())),
        conversoes=("conversoes", "sum"), cliques=("cliques", "sum"), receita=("receita", "sum"),
    ).reset_index()
    t["nao_trabalham"] = n - t["trabalham"]
    t["adesao"] = t["trabalham"] / max(n, 1)
    return t.sort_values(["trabalham", "conversoes"], ascending=False).reset_index(drop=True), n


PERFIL = {
    SIT_CONV: "Já converte em outras campanhas: boa chance de expandir.",
    SIT_TRAF: "Gera tráfego mas não converte: testar uma campanha que converte bem no segmento.",
    SIT_PARADO: "Está conectado, mas sem movimento: precisa de ativação.",
    SIT_SEM: "Ainda sem campanhas: oportunidade de ativação.",
}
BONUS = {SIT_CONV: 15, SIT_TRAF: 10, SIT_SEM: 5, SIT_PARADO: 3}


def recomendacoes(seg_ex, ra, ca, min_afiliados=2, max_por_afiliado=3, incluir_sem_segmento=False):
    """Para cada afiliado, campanhas que funcionam no segmento dele e que ele ainda não trabalha.

    Pontuação (0-100) = adesão no segmento (40) + taxa de afiliados que convertem (40)
                         + volume de conversões (20) + bônus pelo perfil do afiliado.
    """
    trabalhados = set(ca["login"] + "\x1f" + ca["campanha"]) if not ca.empty else set()
    partes, elegiveis = [], {}
    for seg, grp in seg_ex.groupby("segmento"):
        if seg == SEM_SEG and not incluir_sem_segmento:
            continue
        logins = grp["login"].unique()
        if len(logins) < 2:
            continue
        t, n = oportunidades_segmento(seg_ex, ca, seg)
        # campanha forte = alguém do segmento converte com ela; ou, sem estatísticas ainda, tem boa adesão.
        # campanhas com tráfego e zero conversão no segmento NÃO são recomendadas.
        el = t[(t["convertendo"] >= 1) | ((t["trabalham"] >= min_afiliados) & (t["cliques"] == 0))].copy()
        elegiveis[seg] = set(el["campanha"])
        el = el[el["nao_trabalham"] > 0]
        if el.empty:
            continue
        maxc = el["conversoes"].max() or 1
        el["forca"] = (40 * el["trabalham"] / n
                       + 40 * el["convertendo"] / el["trabalham"].clip(lower=1)
                       + 20 * el["conversoes"] / maxc)
        cand = pd.DataFrame({"login": logins}).merge(
            el[["campanha", "forca", "trabalham", "convertendo", "conversoes"]], how="cross")
        cand = cand[~(cand["login"] + "\x1f" + cand["campanha"]).isin(trabalhados)]
        cand["segmento"] = seg
        cand["total_segmento"] = n
        partes.append(cand)

    colunas = ["prioridade", "pontuacao", "login", "nome", "segmento", "campanha_sugerida", "motivo",
               "perfil", "situacao", "telefone", "email"]
    if not partes:
        return pd.DataFrame(columns=colunas), elegiveis
    rec = pd.concat(partes, ignore_index=True)
    rec = rec.merge(ra[["login", "nome", "situacao", "telefone", "email"]], on="login", how="left")
    rec["pontuacao"] = (rec["forca"] + rec["situacao"].map(BONUS).fillna(0)).clip(upper=100).round().astype(int)
    rec["prioridade"] = np.select([rec["pontuacao"] >= 60, rec["pontuacao"] >= 35], ["Alta", "Média"], "Baixa")
    rec["motivo"] = rec.apply(
        lambda r: (f"{int(r.trabalham)} de {int(r.total_segmento)} afiliados de {r.segmento} já trabalham com "
                   f"esta campanha; {int(r.convertendo)} convertem "
                   f"({f'{r.conversoes:,.0f}'.replace(',', '.')} conversões no período)."), axis=1)
    rec["perfil"] = rec["situacao"].map(PERFIL)
    rec = rec.rename(columns={"campanha": "campanha_sugerida"})
    rec = (rec.sort_values(["login", "pontuacao"], ascending=[True, False])
           .drop_duplicates(["login", "campanha_sugerida"]))
    rec = rec.groupby("login", group_keys=False).head(max_por_afiliado)
    rec = rec.sort_values(["pontuacao", "login"], ascending=[False, True]).reset_index(drop=True)
    return rec[colunas], elegiveis


def sem_campanhas_compativeis(seg_ex, ca, ra, elegiveis) -> pd.DataFrame:
    """Afiliados que não trabalham com nenhuma das campanhas fortes do próprio segmento."""
    trab = ca.groupby("login")["campanha"].apply(set).to_dict() if not ca.empty else {}
    linhas = []
    for r in seg_ex.to_dict("records"):
        el = elegiveis.get(r["segmento"])
        if not el:
            continue
        if not (trab.get(r["login"], set()) & el):
            linhas.append({"login": r["login"], "segmento": r["segmento"],
                           "campanhas_fortes_do_segmento": ", ".join(sorted(el)[:6]) + ("…" if len(el) > 6 else "")})
    if not linhas:
        return pd.DataFrame(columns=["login", "nome", "segmento", "situacao", "campanhas_conectadas",
                                     "campanhas_fortes_do_segmento"])
    x = pd.DataFrame(linhas).merge(ra[["login", "nome", "situacao", "campanhas_conectadas"]], on="login", how="left")
    return x[["login", "nome", "segmento", "situacao", "campanhas_conectadas", "campanhas_fortes_do_segmento"]]


def matriz_segmento(seg_ex, ca, ra, segmento, max_campanhas=30) -> pd.DataFrame:
    """Afiliados (linhas) × campanhas (colunas) do segmento."""
    logins = seg_ex.loc[seg_ex["segmento"] == segmento, "login"].unique()
    t, _ = oportunidades_segmento(seg_ex, ca, segmento)
    camps = t["campanha"].head(max_campanhas).tolist()
    sub = ca[ca["login"].isin(logins) & ca["campanha"].isin(camps)].copy()
    simb = {CA_CONV: "✅ converte", CA_TRAF: "🟡 tráfego", CA_PARADA: "🔗 conectado"}
    sub["v"] = sub["situacao"].map(simb)
    base = ra[ra["login"].isin(logins)][["login", "nome"]].copy()
    base["Afiliado"] = np.where(base["nome"].astype(str).str.len() > 0,
                                base["nome"].astype(str) + " (" + base["login"] + ")", base["login"])
    if sub.empty:
        m = pd.DataFrame(index=base["Afiliado"])
    else:
        m = sub.pivot_table(index="login", columns="campanha", values="v", aggfunc="first")
        m = base.set_index("login")[["Afiliado"]].join(m).set_index("Afiliado")
        m = m.reindex(columns=[c for c in camps if c in m.columns])
    m = m.fillna("—  oportunidade")
    if not m.empty and len(m.columns):
        m["_n"] = (m != "—  oportunidade").sum(axis=1)
        m = m.sort_values("_n", ascending=False).drop(columns="_n")
    return m


def sem_correspondencia(af, con, est, ca) -> dict:
    cad = set(af["login"])
    con_at = con[con["status"] == "conectada"]
    r = {}
    r["conexoes_sem_cadastro"] = (con_at[~con_at["login"].isin(cad)].groupby("login")
                                  .agg(campanhas=("campanha", "nunique")).reset_index())
    r["estatisticas_sem_cadastro"] = (est[~est["login"].isin(cad)].groupby("login")
                                      .agg(campanhas=("campanha", "nunique"), cliques=("cliques", "sum"),
                                           conversoes=("conversoes", "sum")).reset_index()
                                      if not est.empty else pd.DataFrame(columns=["login", "campanhas", "cliques", "conversoes"]))
    r["rodando_sem_conexao"] = (ca[~ca["conectada"]][["login", "campanha", "cliques", "conversoes", "receita"]]
                                if not ca.empty else pd.DataFrame(columns=["login", "campanha", "cliques", "conversoes", "receita"]))
    usados = set(con["login"]) | set(est["login"])
    r["afiliados_sem_registros"] = af[~af["login"].isin(usados)][["login", "nome", "segmento"]]
    return r
