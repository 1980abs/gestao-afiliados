"""Exportação para Excel com cabeçalho formatado e colunas ajustadas."""
from __future__ import annotations

import io

import pandas as pd


def excel_bytes(abas: dict[str, pd.DataFrame]) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="xlsxwriter") as xw:
        wb = xw.book
        cab = wb.add_format({"bold": True, "bg_color": "#1F3A5F", "font_color": "#FFFFFF",
                             "border": 1, "valign": "vcenter", "text_wrap": True})
        for nome, df in abas.items():
            aba = nome[:31]
            df = df.copy()
            df.to_excel(xw, sheet_name=aba, index=False, startrow=1, header=False)
            ws = xw.sheets[aba]
            for i, col in enumerate(df.columns):
                ws.write(0, i, str(col), cab)
                amostra = [str(v) for v in df[col].head(300).tolist()]
                larg = max([len(str(col))] + [len(v) for v in amostra]) if len(amostra) else len(str(col))
                ws.set_column(i, i, min(max(10, larg + 2), 60))
            ws.freeze_panes(1, 0)
            if len(df.columns):
                ws.autofilter(0, 0, max(len(df), 1), len(df.columns) - 1)
    return buf.getvalue()
