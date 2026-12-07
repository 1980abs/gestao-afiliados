"""Leitura das planilhas, detecção automática de colunas e padronização dos dados."""
from __future__ import annotations

import io
import json
import re
import unicodedata
from datetime import date

import pandas as pd

# Campos de cada base. "sin" = nomes de coluna reconhecidos automaticamente.
BASES = {
    "afiliados": {
        "titulo": "Meus Afiliados",
        "campos": {
            "login": {"rotulo": "Login do afiliado", "obrigatorio": True,
                      "sin": ["login", "login do afiliado", "login afiliado", "usuario", "username", "user",
                              "id do afiliado", "id afiliado", "webmaster", "publisher", "parceiro", "afiliado"]},
            "nome": {"rotulo": "Nome", "obrigatorio": False,
                     "sin": ["nome", "name", "nome do afiliado", "nome completo", "razao social", "responsavel"]},
            "email": {"rotulo": "E-mail", "obrigatorio": False,
                      "sin": ["email", "e mail", "mail", "endereco de email"]},
            "telefone": {"rotulo": "Telefone / WhatsApp", "obrigatorio": False,
                         "sin": ["whatsapp", "telefone", "celular", "whats", "fone", "phone", "tel", "contato"]},
            "data_cadastro": {"rotulo": "Data de cadastro", "obrigatorio": False,
                              "sin": ["data de cadastro", "data cadastro", "data de registro", "data registro",
                                      "cadastrado em", "criado em", "data de criacao", "registro", "cadastro", "data"]},
            "segmento": {"rotulo": "Segmentação", "obrigatorio": False,
                         "sin": ["segmento", "segmentacao", "categoria", "nicho", "vertical", "category", "tema", "area"]},
        },
    },
    "conexoes": {
        "titulo": "Campanhas Conectadas",
        "campos": {
            "login": {"rotulo": "Login do afiliado", "obrigatorio": True,
                      "sin": ["login", "login do afiliado", "login afiliado", "usuario", "username", "user",
                              "id do afiliado", "webmaster", "publisher", "afiliado"]},
            "campanha": {"rotulo": "Campanha", "obrigatorio": True,
                         "sin": ["campanha", "campanhas", "nome da campanha", "oferta", "ofertas", "nome da oferta",
                                 "offer", "programa", "campaign", "anunciante"]},
            "data_conexao": {"rotulo": "Data da conexão", "obrigatorio": False,
                             "sin": ["data de conexao", "data conexao", "conectado em", "data de aprovacao", "data"]},
            "status_origem": {"rotulo": "Status (se houver)", "obrigatorio": False,
                              "sin": ["status", "situacao", "estado"]},
        },
    },
    "estatisticas": {
        "titulo": "Estatísticas",
        "campos": {
            "login": {"rotulo": "Login do afiliado", "obrigatorio": True,
                      "sin": ["login", "login do afiliado", "login afiliado", "usuario", "username", "user",
                              "id do afiliado", "webmaster", "publisher", "afiliado"]},
            "campanha": {"rotulo": "Campanha", "obrigatorio": True,
                         "sin": ["campanha", "nome da campanha", "oferta", "nome da oferta", "offer", "programa",
                                 "campaign", "anunciante"]},
            "data": {"rotulo": "Data / período", "obrigatorio": False,
                     "sin": ["data", "dia", "date", "periodo", "mes", "data da acao"]},
            "cliques": {"rotulo": "Cliques / tráfego", "obrigatorio": False,
                        "sin": ["cliques", "clicks", "clique", "click", "visitas", "trafego", "hits", "acessos"]},
            "leads": {"rotulo": "Leads", "obrigatorio": False, "sin": ["leads", "lead"]},
            "vendas": {"rotulo": "Vendas", "obrigatorio": False,
                       "sin": ["vendas", "venda", "sales", "pedidos", "compras"]},
            "conversoes": {"rotulo": "Conversões (total)", "obrigatorio": False,
                           "sin": ["conversoes", "conversao", "total de conversoes", "acoes", "actions",
                                   "total de acoes", "acoes aprovadas", "aprovadas"]},
            "receita": {"rotulo": "Comissão / receita (R$)", "obrigatorio": False,
                        "sin": ["comissao", "comissoes", "receita", "ganhos", "remuneracao", "payout", "revenue",
                                "faturamento", "valor", "pagamento"]},
        },
    },
}

STATUS_IGNORAR_PADRAO = ("rejeit", "recus", "bloq", "cancel", "inativ", "desconect", "negad", "reprov", "suspen")


# --------------------------------------------------------------------------- utilidades
def normalizar(txt) -> str:
    s = unicodedata.normalize("NFKD", str(txt)).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9]+", " ", s.lower())
    return s.strip()


def _eh_csv(nome: str) -> bool:
    return nome.lower().endswith((".csv", ".txt"))


def _ler_csv(conteudo: bytes, **kw) -> pd.DataFrame:
    for enc in ("utf-8-sig", "latin-1"):
        try:
            return pd.read_csv(io.BytesIO(conteudo), sep=None, engine="python", encoding=enc, **kw)
        except UnicodeDecodeError:
            continue
    raise ValueError("Não foi possível ler o CSV.")


def listar_abas(conteudo: bytes, nome: str) -> list[str]:
    if _eh_csv(nome):
        return ["(arquivo CSV)"]
    return pd.ExcelFile(io.BytesIO(conteudo)).sheet_names


def _bruto(conteudo, nome, aba, nrows=None):
    if _eh_csv(nome):
        return _ler_csv(conteudo, header=None, nrows=nrows, dtype=object)
    return pd.read_excel(io.BytesIO(conteudo), sheet_name=aba, header=None, nrows=nrows)


def detectar_cabecalho(conteudo: bytes, nome: str, aba) -> int:
    """Encontra a linha que contém os títulos das colunas (ignora títulos/logos acima da tabela)."""
    raw = _bruto(conteudo, nome, aba, nrows=30)
    contagens = []
    for _, row in raw.iterrows():
        textos = [v for v in row if isinstance(v, str) and v.strip()]
        contagens.append(len(textos))
    if not contagens or max(contagens) == 0:
        return 0
    alvo = max(contagens) * 0.8
    for i, n in enumerate(contagens):
        if n >= alvo:
            return i
    return 0


def ler(conteudo: bytes, nome: str, aba, linha_cabecalho: int) -> pd.DataFrame:
    raw = _bruto(conteudo, nome, aba)
    if linha_cabecalho >= len(raw):
        return pd.DataFrame()
    cab = raw.iloc[linha_cabecalho].tolist()
    df = raw.iloc[linha_cabecalho + 1:].reset_index(drop=True)
    nomes, vistos = [], {}
    for i, c in enumerate(cab):
        n = str(c).strip() if pd.notna(c) and str(c).strip() else f"Coluna {i + 1}"
        if n in vistos:
            vistos[n] += 1
            n = f"{n} ({vistos[n]})"
        else:
            vistos[n] = 1
        nomes.append(n)
    df.columns = nomes
    df = df.dropna(how="all").dropna(axis=1, how="all")
    return df.reset_index(drop=True)


def adivinhar_mapeamento(colunas: list[str], base: str) -> dict:
    campos = BASES[base]["campos"]
    norm = {c: normalizar(c) for c in colunas}
    usado, mapa = set(), {k: None for k in campos}
    # 1ª passada: nome idêntico
    for campo, info in campos.items():
        for s in info["sin"]:
            achou = next((c for c in colunas if norm[c] == s and c not in usado), None)
            if achou:
                mapa[campo] = achou
                usado.add(achou)
                break
    # 2ª passada: nome contém a palavra
    for campo, info in campos.items():
        if mapa[campo]:
            continue
        for s in sorted(info["sin"], key=len, reverse=True):
            achou = next((c for c in colunas if c not in usado and re.search(rf"\b{re.escape(s)}\b", norm[c])), None)
            if achou:
                mapa[campo] = achou
                usado.add(achou)
                break
    return mapa


def limpar_login(v) -> str | None:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    s = str(v).strip().lower()
    return s or None


def limpar_texto(v) -> str | None:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    s = re.sub(r"\s+", " ", str(v)).strip()
    return s or None


def para_numero(serie: pd.Series) -> pd.Series:
    if pd.api.types.is_numeric_dtype(serie):
        return serie.fillna(0).astype(float)

    def conv(v):
        if v is None or (isinstance(v, float) and pd.isna(v)):
            return 0.0
        if isinstance(v, (int, float)):
            return float(v)
        s = re.sub(r"[^\d,.\-]", "", str(v))
        if not s:
            return 0.0
        if "," in s and "." in s:
            s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
        elif "," in s:
            s = s.replace(",", ".")
        elif s.count(".") > 1 or re.fullmatch(r"-?\d{1,3}\.\d{3}", s):
            s = s.replace(".", "")  # 1.234 / 1.234.567 = separador de milhar
        try:
            return float(s)
        except ValueError:
            return 0.0
    return serie.map(conv).astype(float)


def para_data(serie: pd.Series) -> pd.Series:
    """Converte para texto AAAA-MM-DD (aceita datas do Excel e textos dd/mm/aaaa)."""
    def conv(v):
        if v is None or (isinstance(v, float) and pd.isna(v)):
            return None
        if isinstance(v, (pd.Timestamp, date)):
            return pd.Timestamp(v).strftime("%Y-%m-%d")
        if isinstance(v, (int, float)) and 20000 < float(v) < 80000:  # número de série do Excel
            return (pd.Timestamp("1899-12-30") + pd.Timedelta(days=float(v))).strftime("%Y-%m-%d")
        s = str(v).strip()
        if re.fullmatch(r"\d{4}-\d{2}(-\d{2})?.*", s):
            d = pd.to_datetime(s[:10] if len(s) >= 10 else s + "-01", errors="coerce")
        elif re.fullmatch(r"\d{1,2}/\d{4}", s):  # mm/aaaa
            d = pd.to_datetime("01/" + s, dayfirst=True, errors="coerce")
        else:
            d = pd.to_datetime(s, dayfirst=True, errors="coerce")
        return None if pd.isna(d) else d.strftime("%Y-%m-%d")
    return serie.map(conv)


def campanhas_em_lista(serie: pd.Series) -> bool:
    """Indica se as células parecem conter várias campanhas separadas por ; | ou quebra de linha."""
    s = serie.dropna().astype(str)
    if s.empty:
        return False
    return (s.str.contains(r"[;|\n]")).mean() > 0.2


def valores_status(df, mapa) -> list[str]:
    col = mapa.get("status_origem")
    if not col:
        return []
    return sorted(df[col].dropna().astype(str).str.strip().unique().tolist())


def status_ignorar_padrao(valores: list[str]) -> list[str]:
    return [v for v in valores if any(p in normalizar(v) for p in STATUS_IGNORAR_PADRAO)]


# --------------------------------------------------------------------------- preparação
def preparar(base: str, df: pd.DataFrame, mapa: dict, **opc):
    """Devolve (dados_padronizados, avisos, erros)."""
    erros, avisos = [], []
    campos = BASES[base]["campos"]
    for campo, info in campos.items():
        if info["obrigatorio"] and not mapa.get(campo):
            erros.append(f"Indique qual coluna corresponde a **{info['rotulo']}**.")
    if base == "estatisticas" and not any(mapa.get(m) for m in ["cliques", "leads", "vendas", "conversoes", "receita"]):
        erros.append("Indique pelo menos uma coluna de desempenho (cliques, leads, vendas, conversões ou comissão).")
    usados = [c for c in mapa.values() if c]
    if len(usados) != len(set(usados)):
        erros.append("A mesma coluna foi escolhida para dois campos diferentes.")
    if erros or df.empty:
        if df.empty:
            erros.append("A planilha está vazia ou a linha do cabeçalho está errada.")
        return pd.DataFrame(), avisos, erros

    out = pd.DataFrame({"login": df[mapa["login"]].map(limpar_login)})
    vazios = out["login"].isna().sum()
    if vazios:
        avisos.append(f"{vazios} linha(s) sem login foram ignoradas.")

    if base == "afiliados":
        for c in ["nome", "email", "telefone", "segmento"]:
            out[c] = df[mapa[c]].map(limpar_texto) if mapa.get(c) else None
        if mapa.get("email"):
            out["email"] = out["email"].str.lower()
        out["data_cadastro"] = para_data(df[mapa["data_cadastro"]]) if mapa.get("data_cadastro") else None
        if opc.get("guardar_extras", True):
            extras_cols = [c for c in df.columns if c not in usados]
            def ext(row):
                d = {k: limpar_texto(row[k]) if not isinstance(row[k], (pd.Timestamp, date))
                     else pd.Timestamp(row[k]).strftime("%Y-%m-%d") for k in extras_cols}
                d = {k: v for k, v in d.items() if v is not None}
                return json.dumps(d, ensure_ascii=False, sort_keys=True) if d else None
            out["extras"] = df.apply(ext, axis=1) if extras_cols else None
        else:
            out["extras"] = None
        out = out[out["login"].notna()]
        dup = out["login"].duplicated(keep="last").sum()
        if dup:
            avisos.append(f"{dup} login(s) repetidos na planilha — mantida a última ocorrência de cada.")
        out = out.drop_duplicates("login", keep="last")

    elif base == "conexoes":
        out["campanha"] = df[mapa["campanha"]]
        out["data_conexao"] = para_data(df[mapa["data_conexao"]]) if mapa.get("data_conexao") else None
        out["status_origem"] = df[mapa["status_origem"]].map(limpar_texto) if mapa.get("status_origem") else None
        ignorar = set(opc.get("status_ignorar") or [])
        if ignorar:
            antes = len(out)
            out = out[~out["status_origem"].isin(ignorar)]
            if antes - len(out):
                avisos.append(f"{antes - len(out)} linha(s) ignoradas pelo status ({', '.join(sorted(ignorar))}).")
        if opc.get("separar"):
            out["campanha"] = out["campanha"].astype(str).str.split(r"[;|\n]")
            out = out.explode("campanha")
        out["campanha"] = out["campanha"].map(limpar_texto)
        out = out[out["login"].notna() & out["campanha"].notna()]
        out = out.drop_duplicates(["login", "campanha"], keep="last")

    elif base == "estatisticas":
        out["campanha"] = df[mapa["campanha"]].map(limpar_texto)
        for m in ["cliques", "leads", "vendas", "conversoes", "receita"]:
            out[m] = para_numero(df[mapa[m]]) if mapa.get(m) else 0.0
        if not mapa.get("conversoes"):
            out["conversoes"] = out["leads"] + out["vendas"]
        periodo = opc.get("periodo")  # (data_inicio, data_fim) informado na tela
        if mapa.get("data"):
            datas = para_data(df[mapa["data"]])
            out["data_inicio"] = datas
            out["data_fim"] = datas
            sem = out["data_inicio"].isna() & out["login"].notna()
            if sem.any():
                if periodo:
                    out.loc[sem, "data_inicio"] = periodo[0]
                    out.loc[sem, "data_fim"] = periodo[1]
                    avisos.append(f"{sem.sum()} linha(s) sem data válida receberam o período informado.")
                else:
                    avisos.append(f"{sem.sum()} linha(s) sem data válida foram ignoradas.")
        else:
            if not periodo:
                erros.append("Informe o período a que estes números se referem.")
                return pd.DataFrame(), avisos, erros
            out["data_inicio"], out["data_fim"] = periodo
        out = out[out["login"].notna() & out["campanha"].notna() & out["data_inicio"].notna()]
        linhas_total = out["login"].isin(["total", "total geral", "totais", "soma"])
        out = out[~linhas_total]
        out = (out.groupby(["login", "campanha", "data_inicio", "data_fim"], as_index=False)
               [["cliques", "leads", "vendas", "conversoes", "receita"]].sum())

    if out.empty:
        erros.append("Nenhuma linha válida encontrada com as colunas escolhidas.")
    return out.reset_index(drop=True), avisos, erros
