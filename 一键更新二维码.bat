@echo off
chcp 65001 >nul
setlocal
set "PROJ_DIR=%~dp0"
set "DEFAULT_URL=https://oldjiaci.github.io/monument-valley-game/"

echo ========================================================
echo   穹谷 · 微信扫码二维码更新工具
echo ========================================================
echo.
set /p "TARGET_URL=请输入你的 GitHub Pages 链接 (直接回车使用默认 %DEFAULT_URL%): "
if "%TARGET_URL%"=="" set "TARGET_URL=%DEFAULT_URL%"

set "PY_EXE=C:\Users\23564\.gemini\antigravity\scratch\stacked_canopy_pavilion\.venv\Scripts\python.exe"
if not exist "%PY_EXE%" set "PY_EXE=python"

echo.
echo 正在生成二维码...
"%PY_EXE%" "%PROJ_DIR%generate_qr.py" "%TARGET_URL%"
if errorlevel 1 (
  echo [错误] 二维码生成失败，请检查 Python / Pillow 环境。
  pause
  exit /b 1
)

set "DESK_DIR=C:\Users\23564\Desktop\桌面文件\3d建模软件\纪念碑谷小游戏_微信扫码版"
if exist "%DESK_DIR%" (
  copy /Y "%PROJ_DIR%qr_game_pure.png" "%DESK_DIR%\qr_game_pure.png" >nul
  copy /Y "%PROJ_DIR%qr_game_pure.svg" "%DESK_DIR%\qr_game_pure.svg" >nul
  copy /Y "%PROJ_DIR%微信扫码游玩卡片.png" "%DESK_DIR%\微信扫码游玩卡片.png" >nul
  echo 已同步最新二维码至桌面交付文件夹。
)

echo.
echo 完成！微信扫描「微信扫码游玩卡片.png」即可进入：%TARGET_URL%
pause
