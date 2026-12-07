@echo off
chcp 65001 >nul
cd /d "%~dp0\.."

where python >nul 2>&1
if errorlevel 1 (
  echo [Hanni Agent Pet] 未检测到 Python，请先安装 Python 3.10+ : https://www.python.org/downloads/
  pause
  exit /b 1
)

python -c "import PIL" >nul 2>&1
if errorlevel 1 (
  echo [Hanni Agent Pet] 正在首次安装 Pillow 依赖...
  python -m pip install --user Pillow
  if errorlevel 1 (
    echo [Hanni Agent Pet] 安装 Pillow 失败，请手动执行: pip install Pillow
    pause
    exit /b 1
  )
)

echo [Hanni Agent Pet] 正在启动桌面宠物（右键 Hanni 可调节大小/动作/散步/退出）...
start "" pythonw "%~dp0hanni_pet.py" %*
if errorlevel 1 (
  python "%~dp0hanni_pet.py" %*
)
