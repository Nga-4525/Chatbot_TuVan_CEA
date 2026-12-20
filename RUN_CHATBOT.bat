@echo off
setlocal
pushd "%~dp0" || goto error
if not exist "app.py" goto unpack
if not exist "data\processed\chunks.json" goto unpack
set "PY=.venv\Scripts\python.exe"
if exist "%PY%" goto check
py -3.13 -V >nul 2>&1
if errorlevel 1 goto fallback
py -3.13 -m venv .venv || goto error
goto check
:fallback
python -c "import sys; sys.exit(sys.version_info[:2] != (3,13))" || goto missing
python -m venv .venv || goto error
:check
"%PY%" -c "import streamlit, sklearn, scipy, joblib; from src.chatbot import Chatbot" 2>nul
if not errorlevel 1 goto start
echo Cai thu vien lan dau. Vui long giu ket noi Internet...
"%PY%" -m pip install --disable-pip-version-check -r requirements.txt || goto error
:start
"%PY%" -c "from pathlib import Path; from src.indexer import build_index; all((Path('data/index')/f).is_file() for f in ('index_metadata.json','vectorizer.joblib','vectors.npz')) or build_index()" || goto error
echo Dang mo web. Giu cua so nay mo. Nhan Ctrl+C de dung.
"%PY%" launcher.py %1 || goto error
popd
exit /b 0
:unpack
echo Hay giai nen toan bo file ZIP truoc khi chay.
goto error
:missing
echo Can cai Python 3.13 64-bit va chon Add Python to PATH.
:error
echo Khoi dong that bai. Xem thong bao loi ben tren.
pause
exit /b 1
