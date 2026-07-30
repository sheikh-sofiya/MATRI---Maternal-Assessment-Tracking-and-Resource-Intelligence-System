@echo off
cd /d %~dp0
python -m pip install -r requirements.txt
python scripts\init_database.py
python -m streamlit run app.py
