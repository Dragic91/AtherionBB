@echo off
REM Runs server/scripts/70-verify.sh inside WSL. Edit BB_DISTRO / BB_REPO if yours differ.
if "%BB_DISTRO%"=="" set BB_DISTRO=Ubuntu-24.04
if "%BB_REPO%"=="" set BB_REPO=/mnt/e/Bronzebeard/repo
wsl -d %BB_DISTRO% -- bash -lc "cd %BB_REPO%/server && ./scripts/70-verify.sh %*"
if errorlevel 1 (echo. & echo [bb] verify FAILED - see output above & pause & exit /b 1)
