"""Modo demonstração: carrega as planilhas fictícias da pasta exemplos/ quando o banco está vazio."""
from __future__ import annotations

from . import db
from . import importador as imp

ARQUIVOS = [("1_meus_afiliados.xlsx", "afiliados"), ("2_campanhas_conectadas.xlsx", "conexoes"),
            ("3_estatisticas.xlsx", "estatisticas")]


def carregar_exemplos(eng) -> bool:
    if not db.ler(eng, "afiliados").empty:
        return False
    pasta = db.BASE_DIR / "exemplos"
    for arq, base in ARQUIVOS:
        conteudo = (pasta / arq).read_bytes()
        aba = imp.listar_abas(conteudo, arq)[0]
        df = imp.ler(conteudo, arq, aba, imp.detectar_cabecalho(conteudo, arq, aba))
        mapa = imp.adivinhar_mapeamento(list(df.columns), base)
        opc = {}
        if base == "conexoes":
            opc["status_ignorar"] = imp.status_ignorar_padrao(imp.valores_status(df, mapa))
        out, _, erros = imp.preparar(base, df, mapa, **opc)
        if erros:
            return False
        if base == "afiliados":
            db.salvar_afiliados(eng, out, arq)
        elif base == "conexoes":
            db.salvar_conexoes(eng, out, True, arq)
        else:
            db.salvar_estatisticas(eng, out, arq)
    return True
