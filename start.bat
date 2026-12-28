@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist .venv\ready (
  echo Dang cai dat lan dau, can Internet...
  py -3.11 -m venv .venv 2>nul || python -m venv .venv || goto fail
  .venv\Scripts\python -m pip install --disable-pip-version-check -r requirements.txt || goto fail
  echo ok> .venv\ready
)
.venv\Scripts\python run.py %*
pause
exit /b
:fail
echo Cai dat khong thanh cong. Kiem tra Internet va Python roi chay lai.
pause
