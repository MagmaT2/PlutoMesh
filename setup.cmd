@echo off
cd /d "%~dp0"
python -m pip install --no-deps --only-binary=:all: --target vendor --upgrade -r requirements.txt
if errorlevel 1 goto failed
python -c "from pathlib import Path;p=Path('vendor/iio/__init__.py');s=p.read_text(encoding='utf8');p.write_text(s.replace('find_library('+chr(34)+'c'+chr(34)+')',repr('ucrtbase.dll')),encoding='utf8')"
if errorlevel 1 goto failed
python -c "import radio, adi, app"
if errorlevel 1 goto failed
echo Ready. Run PlutoMesh.cmd
exit /b 0
:failed
echo Setup failed. Check Python and libiio.
pause
exit /b 1
