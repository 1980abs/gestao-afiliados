# Sistema de Gestão e Otimização de Afiliados — Actionpay

Sistema web que importa as 3 planilhas (Meus Afiliados, Campanhas Conectadas, Estatísticas), cruza tudo pelo **login** e mostra painel, relatórios e **oportunidades de indicação de campanhas**.

---

## 1. Abrir no seu computador (Windows)

**Pré-requisito (uma vez só):** ter o Python instalado (python.org → Download → na instalação, marque **"Add Python to PATH"**).

**Jeito mais fácil:** dê dois cliques em **`INICIAR_WINDOWS.bat`**.
Na primeira vez ele instala tudo (demora alguns minutos). Depois o sistema abre sozinho no navegador.

**Pelo VS Code:**
1. Arquivo → Abrir Pasta → escolha a pasta `gestao-afiliados-actionpay`
2. Terminal → Novo Terminal
3. Digite (uma linha por vez):
   ```
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   streamlit run app.py
   ```
4. Nas próximas vezes, basta: `.venv\Scripts\activate` e `streamlit run app.py`

Para fechar o sistema: feche a janela preta (ou `Ctrl + C` no terminal).

---

## 2. Como usar

### Primeira vez — importar na ordem
Menu **📥 Importar planilhas**:
1. **Meus Afiliados** → 2. **Campanhas Conectadas** → 3. **Estatísticas**

Em cada uma:
- Envie o arquivo (.xlsx, .xls ou .csv).
- O sistema **acha sozinho** a linha dos títulos e **sugere as colunas** (login, nome, campanha, cliques…). Confira e ajuste se precisar — por isso funciona mesmo se o layout da planilha mudar.
- Veja a **prévia** ("X afiliados novos, Y atualizados…") e só então clique em **✅ Confirmar importação**.

> Para testar sem seus dados, use os arquivos da pasta `exemplos/`.

### Atualizações (semanal, mensal…)
Importe de novo as planilhas novas. O sistema:
- **Meus Afiliados:** inclui quem é novo, atualiza quem mudou e **guarda o histórico** de cada alteração. Célula vazia nunca apaga um dado existente.
- **Campanhas Conectadas:** escolha *Completo* (a planilha é a lista atual de tudo — o que sumiu vira "desconectada", sem apagar o histórico) ou *Parcial* (só acrescenta).
- **Estatísticas:** guarda por período. Reimportar o mesmo período **substitui** os números (não duplica). Se a planilha não tiver coluna de data, você informa o período na tela.
  ⚠️ Não importe o mesmo mês duas vezes em formatos diferentes (diário **e** mensal) — os números seriam somados.

### O que cada tela faz
| Tela | Para quê |
|---|---|
| 📊 Painel gerencial | Indicadores da carteira, funil de ativação, campanhas mais usadas e que mais convertem |
| 👥 Meus afiliados | Pesquisa por login/nome/segmento e **ficha** de cada afiliado (campanhas, números, sugestões, WhatsApp, histórico) |
| 🔗 Campanhas conectadas | Resumo por campanha, por segmento e afiliados com poucas/nenhuma campanha |
| 📈 Desempenho | Diferencia **conectada** × **ativa**: quem converte, quem tem tráfego sem conversão, conectadas paradas |
| 💡 Oportunidades | Compara afiliados do mesmo segmento, aponta quem ainda não trabalha cada campanha e gera **recomendações** |
| 📑 Relatórios | Todos os filtros pedidos + exportação Excel |
| ⚙️ Bases e conferência | Data da última atualização, registros sem correspondência entre planilhas, histórico de importações |

O **período** das estatísticas é escolhido na barra lateral e vale para todas as telas.

### Como o sistema "pensa como gerente"
Para cada segmento, o sistema vê quais campanhas os afiliados dele usam. Uma campanha é considerada **forte no segmento** quando pelo menos um afiliado do segmento **converte** com ela. Para cada afiliado que ainda não trabalha uma campanha forte do seu segmento, gera uma sugestão com **pontuação de 0 a 100**:
- quantos afiliados do segmento já usam a campanha (adesão),
- quantos deles convertem,
- volume de conversões,
- bônus pelo perfil do afiliado (já converte em outras, tem tráfego sem conversão, sem campanhas…).

Campanhas que geram tráfego mas **nunca convertem** no segmento não são recomendadas. Os parâmetros ficam em **Oportunidades → ⚙️ Ajustes**.

Afiliados com mais de um segmento podem ser escritos como `Finanças; Educação`.

---

## 3. Colocar online (para acessar de qualquer lugar)

O jeito gratuito é o **Streamlit Community Cloud**:

1. Crie uma conta no **github.com** e um repositório **privado**; envie esta pasta para ele (no VS Code: ícone de controle de código-fonte → "Publish to GitHub" → escolha *private*).
2. Entre em **share.streamlit.io** com a conta do GitHub → **Create app** → escolha o repositório e o arquivo `app.py`.
3. Em **Advanced settings → Secrets**, cole:
   ```
   APP_PASSWORD = "uma-senha-forte"
   DATABASE_URL = "postgresql://..."
   ```

**Importante sobre os dados online:** o Streamlit Cloud apaga arquivos locais quando o app reinicia. Para os dados não se perderem, use um banco gratuito:
- Crie uma conta no **supabase.com** → New project → em *Connect* copie a **connection string (Session pooler)** e cole em `DATABASE_URL` (troque `[YOUR-PASSWORD]` pela senha do projeto).
- O sistema cria as tabelas sozinho no primeiro acesso.

**Senha:** a planilha tem e-mails e telefones dos afiliados (dados pessoais — LGPD). Online, use **sempre** o `APP_PASSWORD`.

---

## 4. Estrutura dos arquivos
```
app.py                 telas do sistema
core/db.py             banco de dados, importação sem duplicar e histórico
core/importador.py     leitura das planilhas e reconhecimento das colunas
core/analise.py        cruzamentos, situações e recomendações
core/exportar.py       exportação para Excel
exemplos/              planilhas fictícias para teste
dados/                 banco local (criado automaticamente — faça backup desta pasta)
```
