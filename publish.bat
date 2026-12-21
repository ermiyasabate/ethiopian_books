@echo off
cd /d "%~dp0"
where git >nul 2>nul || (echo Git is not installed. Get it from https://git-scm.com/downloads & goto end)
git add -A
git diff --cached --quiet && (echo No changes to publish. & goto end)
git commit -m "Update catalog"
git push
echo.
echo Done. GitHub Pages updates in about a minute.
:end
pause
