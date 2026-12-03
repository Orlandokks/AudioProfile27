@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
if defined AUDIO_PY goto explicit
if not exist "%USERPROFILE%\.conda\environments.txt" goto candidates
for /f "usebackq delims=" %%E in ("%USERPROFILE%\.conda\environments.txt") do (
  if /i "%%~nxE"=="audio-profile27" if exist "%%E\python.exe" (
    set "BOOT=%%E\python.exe"
    goto launch
  )
)
:candidates
for %%D in ("%CONDA_PREFIX%" "%USERPROFILE%\miniforge3" "%LOCALAPPDATA%\miniforge3" "%ProgramData%\miniforge3" "%USERPROFILE%\miniconda3" "%USERPROFILE%\anaconda3" "%ProgramData%\anaconda3") do (
  if not "%%~D"=="" if exist "%%~D\envs\audio-profile27\python.exe" (
    set "BOOT=%%~D\envs\audio-profile27\python.exe"
    goto launch
  )
  if not "%%~D"=="" if exist "%%~D\python.exe" (
    set "BOOT=%%~D\python.exe"
    goto launch
  )
)
where py.exe >nul 2>nul
if errorlevel 1 goto ordinary
py -3 -B start_studio.py %*
goto result
:ordinary
where python.exe >nul 2>nul
if errorlevel 1 goto missing
python -B start_studio.py %*
goto result
:explicit
set "BOOT=%AUDIO_PY%"
:launch
"%BOOT%" -B start_studio.py %*
:result
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" pause
popd
exit /b %RESULT%
:missing
echo Install Miniforge, open Miniforge Prompt in this folder and run:
echo   conda env create -f environment.yml
echo See README.md for offline playback and setup.
pause
popd
exit /b 1
