@echo off
cd /d "%~dp0"
echo 正在召唤小只芋桌宠...
where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw "xiaozhiyu_pet.py"
) else (
    start "" python "xiaozhiyu_pet.py"
)
exit /b 0
