"""SISTEMA DE GESTÃO E OTIMIZAÇÃO DE AFILIADOS — ACTIONPAY

Para abrir:  streamlit run app.py
"""
from __future__ import annotations

import json
import os
from datetime import date, datetime, timedelta

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from core import analise as an
from core import db
from core import importador as imp
from core.exportar import excel_bytes

st.set_page_config(page_title="Gestão de Afiliados • Actionpay", page_icon="📊", layout="wide")

# --------------------------------------------------------------------------- aparência
COR_SIT = {an.SIT_CONV: "#0aac23", an.SIT_TRAF: "#fbb315", an.SIT_PARADO: "#f18a59", an.SIT_SEM: "#a8a8a8"}
ICONE_SIT = {an.SIT_CONV: "✅", an.SIT_TRAF: "🟡", an.SIT_PARADO: "🔗", an.SIT_SEM: "⚪"}
AZUL = "#257de0"
LARANJA = "#f47230"

st.markdown("""
<style>
div[data-testid="stMetric"] {background: var(--secondary-background-color); border-radius: 10px;
  padding: 12px 16px; border: 1px solid rgba(128,128,128,.15);}
div[data-testid="stMetricValue"] {font-size: 1.7rem;}
.oport {border-radius: 10px; padding: 14px 16px; border: 1px solid rgba(128,128,128,.2);
  background: var(--secondary-background-color); margin-bottom: 8px;}
.oport b.n {font-size: 1.6rem; color: #f47230;}
</style>""", unsafe_allow_html=True)

ROT = {
    "login": "Login", "nome": "Nome", "email": "E-mail", "telefone": "Telefone/WhatsApp",
    "segmento": "Segmento", "data_cadastro": "Data de cadastro",
    "campanhas_conectadas": "Campanhas conectadas", "campanhas_ativas": "Campanhas com movimento",
    "campanhas_convertendo": "Campanhas convertendo", "cliques": "Cliques", "leads": "Leads",
    "vendas": "Vendas", "conversoes": "Conversões", "receita": "Comissão (R$)", "situacao": "Situação",
    "trafego": "Tráfego", "conversao": "Conversão", "taxa_conversao": "Taxa de conversão",
    "campanha": "Campanha", "conectada": "Conectada", "ativa": "Com movimento",
    "data_conexao": "Data da conexão", "afiliados_conectados": "Afiliados conectados",
    "afiliados_ativos": "Afiliados com movimento", "afiliados_convertendo": "Afiliados convertendo",
    "conectados_sem_movimento": "Conectados sem movimento", "segmento_principal": "Segmento principal",
    "trabalham": "Trabalham com ela", "conectados": "Conectados", "ativos": "Com movimento",
    "convertendo": "Convertendo", "nao_trabalham": "Ainda NÃO trabalham", "adesao": "Adesão no segmento",
    "prioridade": "Prioridade", "pontuacao": "Pontuação", "campanha_sugerida": "Campanha sugerida",
    "motivo": "Por que indicar", "perfil": "Perfil do afiliado", "campanhas": "Campanhas",
    "afiliados": "Afiliados", "campanhas_fortes_do_segmento": "Campanhas fortes do segmento",
    "status": "Status da conexão", "status_origem": "Status na planilha", "primeira_vez": "Primeira vez visto",
    "ultima_vez": "Última vez visto", "desconectada_em": "Desconectada em",
    "data_inicio": "Data início", "data_fim": "Data fim", "campo": "Campo", "valor_anterior": "Valor anterior",
    "valor_novo": "Valor novo", "data": "Data",
}
CFG = {
    "Taxa de conversão": st.column_config.NumberColumn(format="percent"),
    "Adesão no segmento": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1),
    "Comissão (R$)": st.column_config.NumberColumn(format="R$ %.2f"),
    "Cliques": st.column_config.NumberColumn(format="%d"),
    "Conversões": st.column_config.NumberColumn(format="%d"),
    "Pontuação": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%d"),
}


def rotular(df: pd.DataFrame) -> pd.DataFrame:
    return df.rename(columns=ROT)


def tabela(df: pd.DataFrame, altura=None, **kw):
    d = rotular(df)
    if "Situação" in d.columns:
        d["Situação"] = d["Situação"].map(lambda s: f"{ICONE_SIT.get(s, '')} {s}".strip())
    if altura:
        kw["height"] = min(altura, 35 * len(d) + 40)
    st.dataframe(d, hide_index=True, width="stretch", column_config=CFG, **kw)


def botao_excel(abas: dict, nome: str, rotulo="⬇️ Exportar para Excel", chave=None):
    st.download_button(rotulo, data=excel_bytes({k: rotular(v) for k, v in abas.items()}),
                       file_name=f"{nome}_{date.today():%Y-%m-%d}.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       key=chave or f"xl_{nome}")


def n(v) -> str:
    return f"{v:,.0f}".replace(",", ".")


def estilizar(fig, altura=360):
    fig.update_layout(template="plotly_white", height=altura, margin=dict(l=8, r=8, t=40, b=8),
                      font=dict(color="#191919"), legend=dict(orientation="h", y=-0.15, title=None),
                      bargap=0.25, hoverlabel=dict(bgcolor="white"))
    fig.update_xaxes(gridcolor="#e7e7e7", linecolor="#c2c2c2", title=None)
    fig.update_yaxes(gridcolor="#e7e7e7", linecolor="#c2c2c2", title=None)
    fig.update_traces(selector=dict(type="bar"), marker_line_width=0)
    try:
        fig.update_traces(selector=dict(type="bar"), marker_cornerradius=4)
    except Exception:
        pass
    return fig


def barras_h(df, x, y, titulo, cor=AZUL, altura=None, texto=True):
    d = df.sort_values(x)
    fig = px.bar(d, x=x, y=y, orientation="h", title=titulo, text=x if texto else None)
    fig.update_traces(marker_color=cor, textposition="outside", cliponaxis=False,
                      hovertemplate="%{y}<br>%{x:,.0f}<extra></extra>")
    return estilizar(fig, altura or max(260, 34 * len(d) + 80))


# --------------------------------------------------------------------------- senha
def checar_senha():
    try:
        senha = st.secrets.get("APP_PASSWORD")
    except Exception:
        senha = None
    if not senha or st.session_state.get("logado"):
        return
    st.title("🔒 Gestão de Afiliados • Actionpay")
    with st.form("login"):
        p = st.text_input("Senha de acesso", type="password")
        if st.form_submit_button("Entrar", type="primary"):
            if p == senha:
                st.session_state["logado"] = True
                st.rerun()
            st.error("Senha incorreta.")
    st.stop()


# --------------------------------------------------------------------------- dados
@st.cache_resource
def engine():
    return db.get_engine()


@st.cache_data(show_spinner="Cruzando as planilhas…")
def contexto(versao: str, ini: str | None, fim: str | None):
    eng = engine()
    af = an.preparar_afiliados(db.ler(eng, "afiliados"))
    con = db.ler(eng, "conexoes")
    est_total = db.ler(eng, "estatisticas")
    est = an.filtrar_periodo(est_total, ini, fim)
    seg = an.segmentos_explodidos(af)
    ca = an.visao_campanha_afiliado(con, est)
    ra = an.resumo_afiliados(af, ca)
    rc = an.resumo_campanhas(ca, seg)
    return {"af": af, "con": con, "est": est, "seg": seg, "ca": ca, "ra": ra, "rc": rc}


@st.cache_data(show_spinner="Procurando oportunidades…")
def recomendacoes(versao, ini, fim, min_af, max_af, incluir_sem):
    c = contexto(versao, ini, fim)
    return an.recomendacoes(c["seg"], c["ra"], c["ca"], min_af, max_af, incluir_sem)


@st.cache_data(show_spinner=False)
def ler_planilha(conteudo: bytes, nome: str, aba, linha: int):
    return imp.ler(conteudo, nome, aba, linha)


@st.cache_data(show_spinner=False)
def abas_planilha(conteudo: bytes, nome: str):
    return imp.listar_abas(conteudo, nome)


@st.cache_data(show_spinner=False)
def cabecalho_planilha(conteudo: bytes, nome: str, aba):
    return imp.detectar_cabecalho(conteudo, nome, aba)


def modo_demo() -> bool:
    try:
        v = st.secrets.get("MODO_DEMO", "")
    except Exception:
        v = ""
    return str(v or os.environ.get("MODO_DEMO", "")).strip().lower() in ("1", "true", "sim")


checar_senha()
ENG = engine()
if modo_demo():
    from core.demo import carregar_exemplos
    if carregar_exemplos(ENG):
        st.cache_data.clear()
    st.sidebar.info("🧪 **Modo demonstração** — dados fictícios. Pode importar e mexer à vontade.")
VERSAO = db.versao(ENG)


def barra_lateral():
    with st.sidebar:
        st.markdown("### 📅 Período das estatísticas")
        pmin, pmax = db.periodo_estatisticas(ENG)
        if pmin and pmax:
            dmin, dmax = date.fromisoformat(pmin), date.fromisoformat(pmax)
            opc = st.radio("Mostrar", ["Todo o período", "Escolher datas"], horizontal=True,
                           label_visibility="collapsed")
            if opc == "Escolher datas":
                sel = st.date_input("De / até", value=(dmin, dmax), min_value=dmin, max_value=dmax,
                                    format="DD/MM/YYYY")
                if isinstance(sel, (list, tuple)) and len(sel) == 2:
                    st.session_state["periodo"] = (sel[0].isoformat(), sel[1].isoformat())
            else:
                st.session_state["periodo"] = (None, None)
            ini, fim = st.session_state.get("periodo", (None, None))
            st.caption(f"Dados disponíveis: {dmin:%d/%m/%Y} a {dmax:%d/%m/%Y}")
        else:
            st.session_state["periodo"] = (None, None)
            st.caption("Nenhuma estatística importada ainda.")
        st.divider()
        st.markdown("### 🗂️ Última atualização")
        ult = db.ultimas_atualizacoes(ENG)
        for b, nome in db.NOMES_BASES.items():
            d = ult.get(b)
            st.caption(f"**{nome}:** {pd.Timestamp(d):%d/%m/%Y %H:%M}" if d else f"**{nome}:** nunca importada")


def ctx():
    ini, fim = st.session_state.get("periodo", (None, None))
    return contexto(VERSAO, ini, fim)


def sem_dados():
    st.info("Ainda não há afiliados cadastrados. Vá em **📥 Importar planilhas** e comece pela planilha "
            "**Meus Afiliados**, depois **Campanhas Conectadas** e por fim **Estatísticas**.")


# =========================================================================== PÁGINAS
def pagina_dashboard():
    st.title("📊 Painel gerencial")
    c = ctx()
    ra, rc, ca = c["ra"], c["rc"], c["ca"]
    if ra.empty:
        sem_dados()
        return
    ini, fim = st.session_state.get("periodo", (None, None))
    st.caption("Período das estatísticas: " + (f"{date.fromisoformat(ini):%d/%m/%Y} a {date.fromisoformat(fim):%d/%m/%Y}"
                                              if ini else "todo o período importado"))
    total = len(ra)
    com_camp = int((ra["campanhas_conectadas"] > 0).sum())
    com_traf = int((ra["cliques"] > 0).sum())
    com_conv = int((ra["conversoes"] > 0).sum())
    sem_camp = int((ra["situacao"] == an.SIT_SEM).sum())
    parados = int((ra["situacao"] == an.SIT_PARADO).sum())
    traf_sem = int((ra["situacao"] == an.SIT_TRAF).sum())
    potencial = sem_camp + parados + traf_sem

    def pct(v):
        return f"{n(v)}  ({v / total:.0%})"

    k = st.columns(5)
    k[0].metric("Cadastrados", n(total))
    k[1].metric("Com campanhas", pct(com_camp), help="Afiliados com campanhas conectadas")
    k[2].metric("Gerando tráfego", pct(com_traf))
    k[3].metric("Com conversões", pct(com_conv))
    k[4].metric("Sem conversões", pct(total - com_conv))
    k = st.columns(5)
    k[0].metric("Sem campanhas", n(sem_camp), help="Afiliados sem nenhuma campanha conectada")
    k[1].metric("Sem movimento", n(parados), help="Conectados a campanhas, mas sem cliques nem conversões")
    k[2].metric("Tráfego s/ conversão", n(traf_sem))
    k[3].metric("🎯 A ativar", n(potencial), help="Potencial de ativação: afiliados que ainda não convertem "
                "(sem campanhas, conectados sem movimento ou com tráfego sem conversão).")
    k[4].metric("Conversões", n(ra["conversoes"].sum()), help="Total de conversões no período escolhido")
    if ra["receita"].sum():
        st.caption("Comissão no período: R$ " + f"{ra['receita'].sum():,.2f}".replace(",", "X").replace(".", ",")
                   .replace("X", "."))

    st.divider()
    col1, col2 = st.columns([3, 2])
    with col1:
        x = (c["seg"].merge(ra[["login", "situacao"]], on="login")
             .groupby(["segmento", "situacao"]).size().reset_index(name="afiliados"))
        ordem = x.groupby("segmento")["afiliados"].sum().sort_values().index.tolist()
        fig = px.bar(x, y="segmento", x="afiliados", color="situacao", orientation="h",
                     title="Afiliados por segmento e situação", color_discrete_map=COR_SIT,
                     category_orders={"segmento": ordem[::-1], "situacao": an.ORDEM_SITUACOES})
        fig.update_traces(marker_line_color="white", marker_line_width=2,
                          hovertemplate="%{y}<br>%{fullData.name}: %{x}<extra></extra>")
        estilizar(fig, max(320, 34 * len(ordem) + 120))
        fig.update_traces(marker_line_width=2)
        st.plotly_chart(fig, width="stretch")
    with col2:
        etapas = ["Cadastrados", "Com campanhas", "Gerando tráfego", "Convertendo"]
        vals = [total, com_camp, com_traf, com_conv]
        fig = go.Figure(go.Funnel(y=etapas, x=vals, textinfo="value+percent initial",
                                  marker=dict(color=["#84b9f3", "#519ced", "#257de0", "#1757ac"]),
                                  connector=dict(fillcolor="#eef4fc", line=dict(width=0))))
        fig.update_layout(title="Funil de ativação da carteira")
        st.plotly_chart(estilizar(fig, 360), width="stretch")

    col1, col2 = st.columns(2)
    with col1:
        top = rc.nlargest(10, "afiliados_conectados")
        if not top.empty:
            st.plotly_chart(barras_h(top, "afiliados_conectados", "campanha",
                                     "Campanhas mais utilizadas (afiliados conectados)"), width="stretch")
    with col2:
        top = rc[rc["conversoes"] > 0].nlargest(10, "conversoes")
        if top.empty:
            st.info("Ainda não há conversões registradas no período.")
        else:
            st.plotly_chart(barras_h(top, "conversoes", "campanha", "Campanhas com mais conversões", cor=LARANJA),
                            width="stretch")

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("#### 🏆 Afiliados que mais convertem")
        tabela(ra[ra["conversoes"] > 0].nlargest(10, "conversoes")[
            ["login", "nome", "segmento", "campanhas_convertendo", "cliques", "conversoes"]])
    with col2:
        st.markdown("#### 🎯 Melhores oportunidades de indicação")
        rec, _ = recomendacoes(VERSAO, *st.session_state.get("periodo", (None, None)), 2, 3, False)
        if rec.empty:
            st.caption("Sem oportunidades calculadas ainda (precisa de segmentos e campanhas conectadas).")
        else:
            tabela(rec.head(10)[["pontuacao", "login", "nome", "segmento", "campanha_sugerida"]])
            st.caption("Lista completa em **💡 Oportunidades**.")


# --------------------------------------------------------------------------- IMPORTAÇÃO
def pagina_importar():
    st.title("📥 Importar planilhas")
    st.write("Importe sempre que houver atualização. O sistema reconhece cada afiliado pelo **login**: "
             "quem já existe é **atualizado**, quem é novo é **incluído**, e nada é apagado sem você ver antes. "
             "Você confere a **prévia** e só então confirma.")
    t = st.tabs(["1️⃣ Meus Afiliados", "2️⃣ Campanhas Conectadas", "3️⃣ Estatísticas"])
    for aba, base in zip(t, ["afiliados", "conexoes", "estatisticas"]):
        with aba:
            fluxo_importacao(base)


def fluxo_importacao(base: str):
    cfg = imp.BASES[base]
    msg = st.session_state.pop(f"ok_{base}", None)
    if msg:
        st.success(msg)
    up = st.file_uploader(f"Planilha **{cfg['titulo']}** (Excel .xlsx/.xls ou CSV)",
                          type=["xlsx", "xlsm", "xls", "csv"], key=f"up_{base}_{st.session_state.get(f'rst_{base}', 0)}")
    if not up:
        dica = {
            "afiliados": "Colunas esperadas: login, nome, e-mail, telefone/WhatsApp, data de cadastro, segmento. "
                         "As demais colunas também são guardadas.",
            "conexoes": "Uma linha por afiliado + campanha (ou várias campanhas na mesma célula, separadas por ; ).",
            "estatisticas": "Login, campanha e números (cliques, leads, vendas, conversões, comissão). "
                            "Se não houver coluna de data, você informa o período.",
        }[base]
        st.caption(dica)
        return

    conteudo = up.getvalue()
    try:
        abas = abas_planilha(conteudo, up.name)
    except Exception as e:
        st.error(f"Não consegui abrir o arquivo: {e}")
        return
    c1, c2 = st.columns(2)
    aba = c1.selectbox("Aba da planilha", abas, key=f"aba_{base}") if len(abas) > 1 else abas[0]
    auto = cabecalho_planilha(conteudo, up.name, aba)
    linha = int(c2.number_input("Em qual linha estão os títulos das colunas?", min_value=1, value=auto + 1,
                                key=f"lin_{base}_{up.name}_{aba}",
                                help="Detectado automaticamente. Mude se a prévia abaixo estiver estranha.")) - 1
    df = ler_planilha(conteudo, up.name, aba, linha)
    with st.expander(f"👀 Prévia do arquivo — {len(df)} linhas, {len(df.columns)} colunas", expanded=False):
        st.dataframe(df.head(15), width="stretch", hide_index=True)

    st.markdown("##### 🔗 Correspondência das colunas")
    st.caption("O sistema já sugeriu as colunas. Confira e ajuste se necessário (* = obrigatório).")
    palpite = imp.adivinhar_mapeamento(list(df.columns), base)
    opcoes = ["— não usar —"] + list(df.columns)
    mapa, cols = {}, st.columns(3)
    for i, (campo, info) in enumerate(cfg["campos"].items()):
        idx = opcoes.index(palpite[campo]) if palpite.get(campo) in opcoes else 0
        esc = cols[i % 3].selectbox(info["rotulo"] + (" *" if info["obrigatorio"] else ""), opcoes, index=idx,
                                    key=f"map_{base}_{campo}_{up.name}_{aba}_{linha}")
        mapa[campo] = None if esc == opcoes[0] else esc

    opc = {}
    if base == "afiliados":
        opc["guardar_extras"] = st.checkbox("Guardar também as demais colunas da planilha", value=True)
    elif base == "conexoes":
        modo = st.radio("Este arquivo é…", [
            "Completo — é a lista atual de TODAS as conexões",
            "Parcial — só quero adicionar/atualizar estas conexões"],
            help="No modo completo, conexões que existiam antes e não estão no arquivo passam a "
                 "'desconectada' (o histórico é mantido, nada é apagado).")
        opc["completo"] = modo.startswith("Completo")
        if mapa.get("campanha"):
            opc["separar"] = st.checkbox("Separar várias campanhas escritas na mesma célula (; | ou quebra de linha)",
                                         value=imp.campanhas_em_lista(df[mapa["campanha"]]))
        vals = imp.valores_status(df, mapa)
        if vals:
            opc["status_ignorar"] = st.multiselect(
                "Ignorar linhas com estes status (não contam como conectadas)", vals,
                default=imp.status_ignorar_padrao(vals), placeholder="Nenhum")
    elif base == "estatisticas":
        if mapa.get("data"):
            st.caption("📅 O período será lido da coluna de data de cada linha.")
            usar = st.checkbox("Linhas sem data válida: usar um período informado por mim", value=False)
        else:
            st.warning("A planilha não tem coluna de data. Informe a que período estes números se referem:")
            usar = True
        if usar:
            hoje = date.today()
            ini_pad = (hoje.replace(day=1) - timedelta(days=1)).replace(day=1)
            fim_pad = hoje.replace(day=1) - timedelta(days=1)
            per = st.date_input("Período dos números", value=(ini_pad, fim_pad), format="DD/MM/YYYY",
                                key=f"per_{up.name}")
            if isinstance(per, (list, tuple)) and len(per) == 2:
                opc["periodo"] = (per[0].isoformat(), per[1].isoformat())

    out, avisos, erros = imp.preparar(base, df, mapa, **{k: v for k, v in opc.items() if k != "completo"})
    for e in erros:
        st.error(e)
    if erros:
        return
    for a in avisos:
        st.warning(a)

    st.markdown("##### 🔍 O que vai acontecer ao confirmar")
    if base == "afiliados":
        novos, mud, upd, iguais = db.comparar_afiliados(ENG, out)
        m = st.columns(4)
        m[0].metric("Linhas válidas", n(len(out)))
        m[1].metric("🆕 Afiliados novos", n(len(novos)))
        m[2].metric("✏️ Cadastros atualizados", n(len(upd)))
        m[3].metric("Sem alteração", n(iguais))
        if len(novos):
            with st.expander(f"Ver os {len(novos)} afiliados novos"):
                tabela(novos[["login", "nome", "email", "telefone", "segmento", "data_cadastro"]])
        if len(mud):
            with st.expander(f"Ver as {len(mud)} alterações de dados"):
                tabela(mud)
    elif base == "conexoes":
        r = db.comparar_conexoes(ENG, out, opc["completo"])
        m = st.columns(5)
        m[0].metric("Conexões no arquivo", n(len(out)))
        m[1].metric("🆕 Novas conexões", n(len(r["novas"])))
        m[2].metric("🔄 Reativadas", n(len(r["reativadas"])))
        m[3].metric("⛔ Passarão a desconectadas", n(len(r["desconectar"])))
        m[4].metric("⚠️ Logins sem cadastro", n(len(r["sem_cadastro"])))
        if r["sem_cadastro"]:
            with st.expander("Logins que não estão em Meus Afiliados"):
                st.write(", ".join(r["sem_cadastro"][:300]))
        if len(r["desconectar"]):
            with st.expander("Conexões que passarão a 'desconectada'"):
                tabela(r["desconectar"][["login", "campanha"]])
    else:
        r = db.comparar_estatisticas(ENG, out)
        m = st.columns(5)
        m[0].metric("Registros", n(len(out)))
        m[1].metric("Período", f"{date.fromisoformat(out['data_inicio'].min()):%d/%m/%y} – "
                                f"{date.fromisoformat(out['data_fim'].max()):%d/%m/%y}")
        m[2].metric("🔁 Substituirão dados já importados", n(r["substituir"]),
                    help="Mesmo afiliado + campanha + período: os números novos substituem os antigos.")
        m[3].metric("⚠️ Logins sem cadastro", n(len(r["sem_cadastro"])))
        m[4].metric("Rodando sem conexão registrada", n(len(r["sem_conexao"])))
        st.caption(f"Totais do arquivo: {n(out['cliques'].sum())} cliques · {n(out['conversoes'].sum())} conversões")

    with st.expander("Ver os dados como serão gravados"):
        st.dataframe(out.head(200), width="stretch", hide_index=True)

    if st.button("✅ Confirmar importação", type="primary", key=f"conf_{base}"):
        with st.spinner("Gravando…"):
            if base == "afiliados":
                r = db.salvar_afiliados(ENG, out, up.name)
                txt = f"{r['novos']} novos, {r['atualizados']} atualizados, {r['sem_alteracao']} sem alteração."
            elif base == "conexoes":
                r = db.salvar_conexoes(ENG, out, opc["completo"], up.name)
                txt = (f"{r['novas']} novas conexões, {r['reativadas']} reativadas, {r['mantidas']} mantidas, "
                       f"{r['desconectadas']} desconectadas.")
            else:
                r = db.salvar_estatisticas(ENG, out, up.name)
                txt = f"{r['novos']} registros novos, {r['substituidos']} substituídos."
        st.cache_data.clear()
        st.session_state[f"ok_{base}"] = f"Importação concluída: {txt}"
        st.session_state[f"rst_{base}"] = st.session_state.get(f"rst_{base}", 0) + 1
        st.rerun()


# --------------------------------------------------------------------------- AFILIADOS
def pagina_afiliados():
    st.title("👥 Meus afiliados")
    c = ctx()
    ra = c["ra"]
    if ra.empty:
        sem_dados()
        return
    f1, f2, f3 = st.columns([2, 1, 1])
    busca = f1.text_input("🔎 Pesquisar por login, nome ou e-mail")
    segs = sorted(c["seg"]["segmento"].unique())
    fseg = f2.multiselect("Segmento", segs, placeholder="Todos")
    fsit = f3.multiselect("Situação", an.ORDEM_SITUACOES, placeholder="Todos")
    x = ra.copy()
    if busca:
        b = busca.strip().lower()
        x = x[x["login"].str.contains(b, regex=False, na=False)
              | x["nome"].str.lower().str.contains(b, regex=False, na=False)
              | x["email"].fillna("").str.contains(b, regex=False)]
    if fseg:
        x = x[x["login"].isin(c["seg"][c["seg"]["segmento"].isin(fseg)]["login"])]
    if fsit:
        x = x[x["situacao"].isin(fsit)]
    st.caption(f"{len(x)} afiliado(s)")
    cols = ["login", "nome", "segmento", "situacao", "campanhas_conectadas", "campanhas_ativas",
            "cliques", "conversoes", "receita", "email", "telefone", "data_cadastro"]
    tabela(x[cols], altura=420)
    botao_excel({"Afiliados": x[cols]}, "afiliados")

    st.divider()
    st.subheader("📇 Ficha do afiliado")
    opcoes = x["login"].tolist()
    if not opcoes:
        return
    nomes = dict(zip(ra["login"], ra["nome"]))
    login = st.selectbox("Escolha o afiliado", opcoes,
                         format_func=lambda l: f"{l} — {nomes.get(l, '')}" if nomes.get(l) else l)
    ficha(login, c)


def ficha(login, c):
    r = c["ra"].set_index("login").loc[login]
    af = c["af"].set_index("login").loc[login]
    col1, col2 = st.columns([1, 2])
    with col1:
        st.markdown(f"### {r['nome'] or login}")
        st.markdown(f"**Login:** `{login}`  \n**Segmento:** {r['segmento']}  \n"
                    f"**E-mail:** {r['email'] or '—'}  \n**Telefone/WhatsApp:** {r['telefone'] or '—'}  \n"
                    f"**Cadastro:** {r['data_cadastro'] or '—'}  \n"
                    f"**Situação:** {ICONE_SIT[r['situacao']]} {r['situacao']}")
        tel = "".join(ch for ch in str(r["telefone"] or "") if ch.isdigit())
        if len(tel) >= 10:
            if not tel.startswith("55") and len(tel) <= 11:
                tel = "55" + tel
            st.link_button("💬 Abrir WhatsApp", f"https://wa.me/{tel}")
        if af.get("extras"):
            with st.expander("Outras informações da planilha"):
                for k, v in json.loads(af["extras"]).items():
                    st.markdown(f"**{k}:** {v}")
    with col2:
        m = st.columns(4)
        m[0].metric("Conectadas", r["campanhas_conectadas"])
        m[1].metric("Com movimento", r["campanhas_ativas"])
        m[2].metric("Cliques", n(r["cliques"]))
        m[3].metric("Conversões", n(r["conversoes"]))
        camp = c["ca"][c["ca"]["login"] == login]
        st.markdown("**Campanhas do afiliado**")
        if camp.empty:
            st.caption("Nenhuma campanha conectada ou com movimento.")
        else:
            d = camp[["campanha", "conectada", "situacao", "cliques", "conversoes", "receita", "taxa_conversao"]].copy()
            d["conectada"] = d["conectada"].map({True: "Sim", False: "Não (rodando sem conexão)"})
            tabela(d.sort_values("conversoes", ascending=False))
    rec, _ = recomendacoes(VERSAO, *st.session_state.get("periodo", (None, None)), 2, 10, True)
    rr = rec[rec["login"] == login]
    st.markdown("**💡 Campanhas que vale indicar para este afiliado**")
    if rr.empty:
        st.caption("Nenhuma sugestão no momento.")
    else:
        tabela(rr[["prioridade", "pontuacao", "campanha_sugerida", "motivo"]])
    h = db.ler(ENG, "afiliados_historico")
    h = h[h["login"] == login].sort_values("data", ascending=False)
    with st.expander(f"🕓 Histórico de alterações ({len(h)})"):
        if not h.empty:
            h["data"] = pd.to_datetime(h["data"]).dt.strftime("%d/%m/%Y %H:%M")
            tabela(h[["data", "campo", "valor_anterior", "valor_novo"]])


# --------------------------------------------------------------------------- CAMPANHAS
def pagina_campanhas():
    st.title("🔗 Campanhas conectadas")
    c = ctx()
    if c["ra"].empty and c["con"].empty:
        sem_dados()
        return
    ra, rc = c["ra"], c["rc"]
    t1, t2, t3 = st.tabs(["Por campanha", "Por segmento", "Afiliados com poucas campanhas"])
    with t1:
        busca = st.text_input("🔎 Filtrar campanha")
        x = rc[rc["campanha"].str.contains(busca, case=False, regex=False)] if busca else rc
        cols = ["campanha", "segmento_principal", "afiliados_conectados", "afiliados_ativos", "afiliados_convertendo",
                "conectados_sem_movimento", "cliques", "conversoes", "taxa_conversao", "receita"]
        tabela(x[cols], altura=450)
        botao_excel({"Campanhas": x[cols]}, "campanhas")
        camps = x["campanha"].tolist()
        if camps:
            sel = st.selectbox("Ver afiliados de uma campanha", camps)
            d = c["ca"][c["ca"]["campanha"] == sel].merge(ra[["login", "nome", "segmento"]], on="login", how="left")
            tabela(d[["login", "nome", "segmento", "conectada", "situacao", "cliques", "conversoes", "receita"]]
                   .sort_values("conversoes", ascending=False))
    with t2:
        cps = an.campanhas_por_segmento(c["ca"], c["seg"])
        segs = sorted(cps["segmento"].unique())
        if not segs:
            st.caption("Sem dados.")
        else:
            s = st.selectbox("Segmento", segs, key="seg_camp")
            tabela(cps[cps["segmento"] == s].drop(columns="segmento"))
            botao_excel({"Campanhas por segmento": cps}, "campanhas_por_segmento", "⬇️ Exportar todos os segmentos")
    with t3:
        lim = st.slider("Considerar 'poucas campanhas' quem tem até", 1, 10, 2)
        x = ra[ra["campanhas_conectadas"] <= lim].sort_values("campanhas_conectadas")
        k = st.columns(2)
        k[0].metric("Sem nenhuma campanha", n((ra["campanhas_conectadas"] == 0).sum()))
        k[1].metric(f"Com 1 a {lim} campanhas", n(((ra["campanhas_conectadas"] > 0) &
                                                  (ra["campanhas_conectadas"] <= lim)).sum()))
        cols = ["login", "nome", "segmento", "campanhas_conectadas", "situacao", "telefone", "email"]
        tabela(x[cols], altura=420)
        botao_excel({"Poucas campanhas": x[cols]}, "poucas_campanhas")


# --------------------------------------------------------------------------- DESEMPENHO
def pagina_desempenho():
    st.title("📈 Estatísticas e desempenho")
    c = ctx()
    ca = c["ca"].merge(c["ra"][["login", "nome", "segmento"]], on="login", how="left")
    if ca.empty:
        st.info("Importe **Campanhas Conectadas** e **Estatísticas** para ver o desempenho.")
        return
    ca["segmento"] = ca["segmento"].fillna("Sem cadastro")
    k = st.columns(4)
    k[0].metric("✅ Convertendo", n((ca["situacao"] == an.CA_CONV).sum()), "afiliado × campanha", delta_color="off")
    k[1].metric("🟡 Tráfego sem conversão", n((ca["situacao"] == an.CA_TRAF).sum()), "afiliado × campanha",
                delta_color="off")
    k[2].metric("🔗 Conectada sem movimento", n((ca["situacao"] == an.CA_PARADA).sum()), "afiliado × campanha",
                delta_color="off")
    k[3].metric("⚠️ Rodando sem conexão registrada", n((~ca["conectada"]).sum()), "afiliado × campanha",
                delta_color="off")
    st.caption("**Conectada** = aparece em Campanhas Conectadas. **Com movimento/ativa** = tem cliques ou conversões "
               "nas Estatísticas do período.")
    cols = ["login", "nome", "segmento", "campanha", "conectada", "situacao", "cliques", "leads", "vendas",
            "conversoes", "taxa_conversao", "receita"]
    abas = st.tabs(["✅ Gerando conversões", "🟡 Tráfego sem conversão", "🔗 Conectadas sem movimento",
                    "⚠️ Sem conexão registrada", "Todas"])
    filtros = [ca["situacao"] == an.CA_CONV, ca["situacao"] == an.CA_TRAF, ca["situacao"] == an.CA_PARADA,
               ~ca["conectada"], pd.Series(True, index=ca.index)]
    nomes = ["convertendo", "trafego_sem_conversao", "conectadas_sem_movimento", "sem_conexao", "desempenho"]
    for aba, f, nm in zip(abas, filtros, nomes):
        with aba:
            d = ca[f].sort_values(["conversoes", "cliques"], ascending=False)[cols]
            st.caption(f"{len(d)} registro(s)")
            tabela(d, altura=430)
            botao_excel({nm: d}, nm, chave=f"xl_des_{nm}")

    est = c["est"]
    if not est.empty and est["data_inicio"].nunique() > 1:
        st.divider()
        e = est.copy()
        e["mes"] = e["data_inicio"].str[:7]
        g = e.groupby("mes")[["cliques", "conversoes"]].sum().reset_index()
        c1, c2 = st.columns(2)
        f = px.bar(g, x="mes", y="cliques", title="Cliques por mês")
        f.update_traces(marker_color=AZUL, hovertemplate="%{x}<br>%{y:,.0f} cliques<extra></extra>")
        c1.plotly_chart(estilizar(f, 300), width="stretch")
        f = px.bar(g, x="mes", y="conversoes", title="Conversões por mês")
        f.update_traces(marker_color=LARANJA, hovertemplate="%{x}<br>%{y:,.0f} conversões<extra></extra>")
        c2.plotly_chart(estilizar(f, 300), width="stretch")


# --------------------------------------------------------------------------- OPORTUNIDADES
def pagina_oportunidades():
    st.title("💡 Inteligência de segmentação e oportunidades")
    c = ctx()
    if c["ra"].empty:
        sem_dados()
        return
    with st.expander("⚙️ Ajustes das recomendações"):
        a1, a2, a3 = st.columns(3)
        min_af = a1.number_input("Campanha precisa ter pelo menos X afiliados do segmento (ou 1 convertendo)",
                                 1, 50, 2)
        max_af = a2.number_input("Máximo de sugestões por afiliado", 1, 20, 3)
        incl = a3.checkbox("Incluir afiliados 'Sem segmento'", False)
    periodo = st.session_state.get("periodo", (None, None))
    rec, eleg = recomendacoes(VERSAO, *periodo, int(min_af), int(max_af), incl)

    t1, t2, t3, t4 = st.tabs(["🧭 Comparar segmento", "🎯 Recomendações", "🚀 Potencial de expansão",
                              "🧩 Matriz afiliado × campanha"])
    segs = sorted(s for s in c["seg"]["segmento"].unique() if incl or s != an.SEM_SEG)
    with t1:
        if not segs:
            st.info("Os afiliados ainda não têm segmento preenchido.")
        else:
            s = st.selectbox("Segmento", segs, key="seg_op")
            tab, total = an.oportunidades_segmento(c["seg"], c["ca"], s)
            st.markdown(f"### Segmento: {s} — **{total} afiliados cadastrados**")
            if tab.empty:
                st.caption("Nenhum afiliado deste segmento tem campanhas ainda.")
            else:
                st.markdown("**Oportunidades identificadas pelo sistema**")
                cards = st.columns(min(4, len(tab)))
                for i, r in enumerate(tab.head(4).to_dict("records")):
                    cards[i].markdown(
                        f"<div class='oport'>Afiliados que <b>não</b> trabalham com<br><b>{r['campanha']}</b><br>"
                        f"<b class='n'>{r['nao_trabalham']}</b> de {total}</div>", unsafe_allow_html=True)
                tabela(tab[["campanha", "trabalham", "conectados", "ativos", "convertendo", "conversoes",
                            "nao_trabalham", "adesao"]], altura=380)
                d = tab.head(15).copy()
                fig = go.Figure()
                fig.add_bar(y=d["campanha"], x=d["trabalham"], name="Já trabalham", orientation="h",
                            marker_color=AZUL, hovertemplate="%{y}<br>Já trabalham: %{x}<extra></extra>")
                fig.add_bar(y=d["campanha"], x=d["nao_trabalham"], name="Ainda não trabalham (oportunidade)",
                            orientation="h", marker_color="#cce3fd",
                            hovertemplate="%{y}<br>Oportunidade: %{x}<extra></extra>")
                fig.update_layout(barmode="stack", title=f"Cobertura das campanhas em {s}",
                                  yaxis=dict(autorange="reversed"))
                fig.update_traces(marker_line_color="white", marker_line_width=2)
                st.plotly_chart(estilizar(fig, max(280, 34 * len(d) + 120)), width="stretch")
                st.markdown("**Afiliados do segmento que ainda não trabalham com uma campanha**")
                camp = st.selectbox("Campanha", tab["campanha"].tolist(), key="camp_op")
                logins = c["seg"][c["seg"]["segmento"] == s]["login"]
                ja = set(c["ca"][c["ca"]["campanha"] == camp]["login"])
                faltam = c["ra"][c["ra"]["login"].isin(logins) & ~c["ra"]["login"].isin(ja)]
                cols = ["login", "nome", "situacao", "campanhas_conectadas", "conversoes", "telefone", "email"]
                tabela(faltam[cols].sort_values("conversoes", ascending=False))
                botao_excel({f"Sem {camp}"[:31]: faltam[cols]}, "oportunidade_campanha", chave="xl_falta")
    with t2:
        if rec.empty:
            st.info("Nenhuma recomendação. Verifique se os afiliados têm segmento e se há campanhas conectadas.")
        else:
            k = st.columns(4)
            k[0].metric("Sugestões", n(len(rec)))
            k[1].metric("Afiliados a contatar", n(rec["login"].nunique()))
            k[2].metric("Prioridade alta", n((rec["prioridade"] == "Alta").sum()))
            k[3].metric("Campanhas sugeridas", n(rec["campanha_sugerida"].nunique()))
            f1, f2, f3 = st.columns(3)
            fs = f1.multiselect("Segmento", sorted(rec["segmento"].unique()), key="rec_seg", placeholder="Todos")
            fp = f2.multiselect("Prioridade", ["Alta", "Média", "Baixa"], key="rec_pri", placeholder="Todos")
            fc = f3.multiselect("Campanha sugerida", sorted(rec["campanha_sugerida"].unique()), key="rec_camp", placeholder="Todos")
            x = rec
            if fs:
                x = x[x["segmento"].isin(fs)]
            if fp:
                x = x[x["prioridade"].isin(fp)]
            if fc:
                x = x[x["campanha_sugerida"].isin(fc)]
            tabela(x, altura=480)
            botao_excel({"Recomendações": x}, "recomendacoes")
            st.caption("Pontuação = adesão da campanha no segmento + % de afiliados que convertem com ela + volume "
                       "de conversões + bônus pelo perfil do afiliado.")
    with t3:
        ra = c["ra"]
        st.markdown("##### 🏆 Bom desempenho — candidatos a receber campanhas semelhantes")
        top = ra[ra["conversoes"] > 0].sort_values("conversoes", ascending=False).copy()
        top["sugestoes"] = top["login"].map(rec.groupby("login").size()).fillna(0).astype(int)
        cols = ["login", "nome", "segmento", "campanhas_convertendo", "conversoes", "taxa_conversao", "sugestoes"]
        tabela(top[cols].rename(columns={"sugestoes": "Sugestões disponíveis"}), altura=300)
        st.markdown("##### 🟡 Têm tráfego, mas não convertem")
        tr = ra[ra["situacao"] == an.SIT_TRAF].sort_values("cliques", ascending=False)
        tabela(tr[["login", "nome", "segmento", "campanhas_ativas", "cliques", "telefone"]], altura=260)
        st.markdown("##### 🧩 Não exploram as campanhas fortes do próprio segmento")
        sc = an.sem_campanhas_compativeis(c["seg"], c["ca"], ra, eleg)
        tabela(sc, altura=260)
        st.markdown("##### 🔗 Conectados, mas sem movimento")
        pa = ra[ra["situacao"] == an.SIT_PARADO]
        tabela(pa[["login", "nome", "segmento", "campanhas_conectadas", "telefone", "email"]], altura=260)
        botao_excel({"Bom desempenho": top[cols], "Tráfego sem conversão": tr, "Sem campanhas compatíveis": sc,
                     "Conectados sem movimento": pa}, "potencial_expansao", "⬇️ Exportar as 4 listas")
    with t4:
        if segs:
            s = st.selectbox("Segmento", segs, key="seg_mat")
            m = an.matriz_segmento(c["seg"], c["ca"], c["ra"], s)
            st.caption("✅ converte · 🟡 só tráfego · 🔗 conectado sem movimento · — oportunidade (não trabalha)")
            st.dataframe(m, width="stretch", height=min(700, 38 * len(m) + 40))
            botao_excel({"Matriz": m.reset_index()}, "matriz_segmento", chave="xl_mat")


# --------------------------------------------------------------------------- RELATÓRIOS
def pagina_relatorios():
    st.title("📑 Relatórios")
    c = ctx()
    ca = c["ca"].merge(c["ra"][["login", "nome", "segmento"]], on="login", how="left")
    ra = c["ra"]
    if ra.empty:
        sem_dados()
        return
    ca["segmento"] = ca["segmento"].fillna("Sem cadastro")
    st.caption("O período é escolhido na barra lateral. Os filtros abaixo valem para todas as abas do relatório.")
    f = st.columns(3)
    fseg = f[0].multiselect("Segmento", sorted(c["seg"]["segmento"].unique()), placeholder="Todos")
    faf = f[1].multiselect("Afiliado", sorted(ra["login"]), placeholder="Todos")
    fcamp = f[2].multiselect("Campanha", sorted(ca["campanha"].unique()) if not ca.empty else [], placeholder="Todos")
    f = st.columns(3)
    ftraf = f[0].selectbox("Situação de tráfego", ["Todos", "Com tráfego", "Sem tráfego"])
    fconv = f[1].selectbox("Situação de conversão", ["Todos", "Com conversões", "Sem conversões"])
    fcon = f[2].selectbox("Campanhas conectadas", ["Todos", "Com campanhas conectadas", "Sem campanhas conectadas",
                                                   "Com poucas (1 a 2)"])
    x = ra.copy()
    if fseg:
        x = x[x["login"].isin(c["seg"][c["seg"]["segmento"].isin(fseg)]["login"])]
    if faf:
        x = x[x["login"].isin(faf)]
    if fcamp:
        x = x[x["login"].isin(ca[ca["campanha"].isin(fcamp)]["login"])]
    if ftraf != "Todos":
        x = x[x["trafego"] == ftraf]
    if fconv != "Todos":
        x = x[x["conversao"] == fconv]
    if fcon == "Com campanhas conectadas":
        x = x[x["campanhas_conectadas"] > 0]
    elif fcon == "Sem campanhas conectadas":
        x = x[x["campanhas_conectadas"] == 0]
    elif fcon.startswith("Com poucas"):
        x = x[x["campanhas_conectadas"].between(1, 2)]
    y = ca[ca["login"].isin(x["login"])]
    if fcamp:
        y = y[y["campanha"].isin(fcamp)]

    k = st.columns(4)
    k[0].metric("Afiliados no relatório", n(len(x)))
    k[1].metric("Pares afiliado × campanha", n(len(y)))
    k[2].metric("Cliques", n(y["cliques"].sum()))
    k[3].metric("Conversões", n(y["conversoes"].sum()))
    cols_a = ["login", "nome", "segmento", "situacao", "trafego", "conversao", "campanhas_conectadas",
              "campanhas_ativas", "cliques", "leads", "vendas", "conversoes", "receita", "email", "telefone"]
    cols_c = ["login", "nome", "segmento", "campanha", "conectada", "situacao", "cliques", "leads", "vendas",
              "conversoes", "taxa_conversao", "receita"]
    t1, t2 = st.tabs(["Afiliados", "Afiliado × campanha"])
    with t1:
        tabela(x[cols_a], altura=420)
    with t2:
        tabela(y[cols_c], altura=420)
    ini, fim = st.session_state.get("periodo", (None, None))
    filtros = pd.DataFrame({"Filtro": ["Período", "Segmento", "Afiliado", "Campanha", "Tráfego", "Conversão",
                                       "Campanhas conectadas", "Gerado em"],
                            "Valor": [f"{ini} a {fim}" if ini else "Todo o período", ", ".join(fseg) or "Todos",
                                      ", ".join(faf) or "Todos", ", ".join(fcamp) or "Todas", ftraf, fconv, fcon,
                                      datetime.now().strftime("%d/%m/%Y %H:%M")]})
    rc = an.resumo_campanhas(y.drop(columns=["nome", "segmento"]), c["seg"])
    st.download_button(
        "⬇️ Exportar relatório completo para Excel",
        data=excel_bytes({"Filtros": filtros, "Afiliados": rotular(x[cols_a]),
                          "Afiliado x Campanha": rotular(y[cols_c]), "Resumo por campanha": rotular(rc)}),
        file_name=f"relatorio_afiliados_{date.today():%Y-%m-%d}.xlsx", type="primary",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


# --------------------------------------------------------------------------- BASES
def pagina_bases():
    st.title("⚙️ Bases, histórico e conferência")
    c = ctx()
    st.caption(f"Banco de dados em uso: **{db.tipo_banco(ENG)}**")
    ult = db.ultimas_atualizacoes(ENG)
    k = st.columns(3)
    tot = {"afiliados": len(c["af"]), "conexoes": int((c["con"]["status"] == "conectada").sum()),
           "estatisticas": len(db.ler(ENG, "estatisticas"))}
    for i, (b, nome) in enumerate(db.NOMES_BASES.items()):
        k[i].metric(nome, n(tot[b]), f"atualizada em {pd.Timestamp(ult[b]):%d/%m/%Y %H:%M}" if ult.get(b)
                    else "nunca importada", delta_color="off")

    st.subheader("⚠️ Registros sem correspondência entre as planilhas")
    sc = an.sem_correspondencia(c["af"], c["con"], c["est"], c["ca"])
    t = st.tabs([f"Conexões sem cadastro ({len(sc['conexoes_sem_cadastro'])})",
                 f"Estatísticas sem cadastro ({len(sc['estatisticas_sem_cadastro'])})",
                 f"Rodando sem conexão ({len(sc['rodando_sem_conexao'])})",
                 f"Afiliados sem nenhum registro ({len(sc['afiliados_sem_registros'])})"])
    expl = ["Logins que aparecem em Campanhas Conectadas mas não estão em Meus Afiliados.",
            "Logins que aparecem nas Estatísticas mas não estão em Meus Afiliados.",
            "Afiliado tem movimento na campanha, mas a conexão não aparece em Campanhas Conectadas "
            "(ou o nome da campanha está escrito diferente nas duas planilhas).",
            "Cadastrados que não aparecem nem em Campanhas Conectadas nem em Estatísticas."]
    for aba, chave, e in zip(t, sc, expl):
        with aba:
            st.caption(e)
            tabela(sc[chave], altura=300)
    botao_excel({k: v for k, v in sc.items()}, "sem_correspondencia", "⬇️ Exportar conferência")

    st.subheader("🕓 Histórico de importações")
    h = db.ler(ENG, "importacoes").sort_values("id", ascending=False)
    if h.empty:
        st.caption("Nenhuma importação ainda.")
    else:
        h["base"] = h["base"].map(db.NOMES_BASES)
        h["data"] = pd.to_datetime(h["data"]).dt.strftime("%d/%m/%Y %H:%M")
        st.dataframe(h[["data", "base", "arquivo", "linhas", "novos", "atualizados", "sem_correspondencia"]]
                     .rename(columns={"data": "Data", "base": "Base", "arquivo": "Arquivo", "linhas": "Linhas",
                                      "novos": "Novos", "atualizados": "Atualizados",
                                      "sem_correspondencia": "Sem correspondência"}),
                     hide_index=True, width="stretch")

    st.subheader("🗑️ Manutenção")
    with st.expander("Apagar dados (use com cuidado)"):
        st.warning("Isto apaga definitivamente. Faça um backup exportando os relatórios antes.")
        alvo = st.selectbox("O que apagar", ["Estatísticas de um período", "Toda a base de Estatísticas",
                                             "Toda a base de Campanhas Conectadas",
                                             "Toda a base Meus Afiliados (e histórico)", "TUDO"])
        if alvo == "Estatísticas de um período":
            per = st.date_input("Período", value=(date.today().replace(day=1), date.today()), format="DD/MM/YYYY")
        conf = st.text_input('Digite APAGAR para confirmar')
        if st.button("Apagar", disabled=conf != "APAGAR"):
            if alvo == "Estatísticas de um período":
                if isinstance(per, (list, tuple)) and len(per) == 2:
                    q = db.apagar_estatisticas_periodo(ENG, per[0].isoformat(), per[1].isoformat())
                    st.success(f"{q} registro(s) apagado(s).")
            else:
                mapa = {"Toda a base de Estatísticas": "estatisticas",
                        "Toda a base de Campanhas Conectadas": "conexoes",
                        "Toda a base Meus Afiliados (e histórico)": "afiliados", "TUDO": "tudo"}
                db.limpar_base(ENG, mapa[alvo])
                st.success("Dados apagados.")
            st.cache_data.clear()
            st.rerun()


# =========================================================================== navegação
barra_lateral()
PAGINAS = [
    (pagina_dashboard, "Painel gerencial", "📊", "painel"),
    (pagina_importar, "Importar planilhas", "📥", "importar"),
    (pagina_afiliados, "Meus afiliados", "👥", "afiliados"),
    (pagina_campanhas, "Campanhas conectadas", "🔗", "campanhas"),
    (pagina_desempenho, "Desempenho", "📈", "desempenho"),
    (pagina_oportunidades, "Oportunidades", "💡", "oportunidades"),
    (pagina_relatorios, "Relatórios", "📑", "relatorios"),
    (pagina_bases, "Bases e conferência", "⚙️", "bases"),
]
inicial = os.environ.get("PAGINA_INICIAL", "painel")
pg = st.navigation([st.Page(f, title=t, icon=i, url_path=u, default=(u == inicial)) for f, t, i, u in PAGINAS])
pg.run()
