@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "DEFAULT_REPO=https://github.com/oldjiaci/monument-valley-game.git"

echo ========================================================
echo   穹谷 · 一键推送至 GitHub 并发布 GitHub Pages
echo ========================================================
echo.
echo [提示] 请先确保已在 GitHub 创建公开仓库（如 monument-valley-game）。
set /p "REPO_URL=请输入仓库地址 (直接回车使用默认 %DEFAULT_REPO%): "
if "%REPO_URL%"=="" set "REPO_URL=%DEFAULT_REPO%"

git remote remove origin >nul 2>&1
git remote add origin "%REPO_URL%"

echo.
echo 正在推送 main 分支到 GitHub（如弹出登录窗口请完成浏览器授权）...
git push -u origin main
if errorlevel 1 (
  echo.
  echo [推送未完成] 请确认：
  echo   1. 已在 GitHub 上创建该仓库；
  echo   2. 已在浏览器授权弹窗中完成 GitHub 登录。
  pause
  exit /b 1
)

echo.
echo 推送成功！请前往仓库 Settings -> Pages 确认 Source 为 "GitHub Actions"（或 main 分支根目录）。
echo 部署完成后（约 1 分钟），微信扫描「微信扫码游玩卡片.png」即可游玩！
pause
