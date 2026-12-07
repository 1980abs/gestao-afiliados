@echo off
cd /d "%~dp0"
echo Preparando o sistema (so demora na primeira vez)...
if not exist .venv (python -m venv .venv)
call .venv\Scripts\activate
pip install -q -r requirements.txt
echo Abrindo o sistema no navegador...
streamlit run app.py
pause
