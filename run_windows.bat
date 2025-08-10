@echo off
setlocal EnableExtensions EnableDelayedExpansion

REM ============================== 
REM  Download Louvor CCR - Windows
REM  Setup + Run (duplo clique)
REM ===============================

title Download Louvor CCR - Iniciando

REM Caminho base = pasta deste script
set "BASE_DIR=%~dp0"
cd /d "%BASE_DIR%"

REM 1) Detectar Python
set "PY_EXE="
where py >nul 2>&1 && set "PY_EXE=py -3"
if not defined PY_EXE (
  where python >nul 2>&1 && set "PY_EXE=python"
)
if not defined PY_EXE (
  echo [ERRO] Python 3 nao encontrado. Instale em https://www.python.org/downloads/ e tente novamente.
  pause
  exit /b 1
)

REM 2) Criar ambiente virtual (se necessario)
set "VENV_DIR=%BASE_DIR%venv"
if not exist "%VENV_DIR%\Scripts\python.exe" (
  echo [INFO] Criando ambiente virtual...
  %PY_EXE% -m venv "%VENV_DIR%"
  if errorlevel 1 (
    echo [ERRO] Falha ao criar o ambiente virtual.
    pause
    exit /b 1
  )
)

REM 3) Ativar venv e instalar dependencias
call "%VENV_DIR%\Scripts\activate.bat"
set "PATH=%VENV_DIR%\Scripts;%PATH%"

echo [INFO] Instalando dependencias (isto pode levar alguns minutos)...
python -m pip install --upgrade pip
if errorlevel 1 (
  echo [ERRO] Falha ao atualizar o pip.
  pause
  exit /b 1
)
python -m pip install -r "%BASE_DIR%requirements.txt"
if errorlevel 1 (
  echo [ERRO] Falha ao instalar dependencias do projeto.
  pause
  exit /b 1
)

REM 4) Garantir FFmpeg (portatil)
set "TOOLS_DIR=%BASE_DIR%tools"
set "FFMPEG_DIR=%TOOLS_DIR%\ffmpeg"
set "FFMPEG_BIN=%FFMPEG_DIR%\bin"

if not exist "%FFMPEG_BIN%\ffmpeg.exe" (
  echo [INFO] Baixando FFmpeg para Windows (build essentials)...
  if not exist "%TOOLS_DIR%" mkdir "%TOOLS_DIR%"
  set "FFMPEG_ZIP=%TOOLS_DIR%\ffmpeg.zip"
  set "FFMPEG_UNZIP=%TOOLS_DIR%\ffmpeg_unzip"

  powershell -NoProfile -ExecutionPolicy Bypass -Command "try { Invoke-WebRequest -Uri 'https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip' -OutFile '%FFMPEG_ZIP%' -UseBasicParsing } catch { Write-Error $_; exit 1 }"
  if errorlevel 1 (
    echo [ERRO] Falha ao baixar FFmpeg. Verifique sua conexao com a internet.
    pause
    exit /b 1
  )

  echo [INFO] Extraindo FFmpeg...
  if exist "%FFMPEG_UNZIP%" rmdir /s /q "%FFMPEG_UNZIP%"
  powershell -NoProfile -ExecutionPolicy Bypass -Command "Expand-Archive -Path '%FFMPEG_ZIP%' -DestinationPath '%FFMPEG_UNZIP%' -Force"
  if errorlevel 1 (
    echo [ERRO] Falha ao extrair o pacote do FFmpeg.
    pause
    exit /b 1
  )

  for /d %%D in ("%FFMPEG_UNZIP%\ffmpeg-*") do (
     if exist "%%D\bin\ffmpeg.exe" (
        echo [INFO] Finalizando instalacao do FFmpeg...
        if not exist "%FFMPEG_BIN%" mkdir "%FFMPEG_BIN%"
        xcopy /e /y "%%D\bin\*" "%FFMPEG_BIN%\" >nul
        goto :ffmpeg_instalado
     )
  )
  echo [ERRO] Nao foi possivel localizar o binario do FFmpeg apos a extracao.
  pause
  exit /b 1

  :ffmpeg_instalado
  del /q "%FFMPEG_ZIP%" >nul 2>&1
  if exist "%FFMPEG_UNZIP%" rmdir /s /q "%FFMPEG_UNZIP%" >nul 2>&1
)

REM 5) Colocar FFmpeg no PATH desta sessao (para o yt-dlp achar)
set "PATH=%FFMPEG_BIN%;%PATH%"

REM 6) Iniciar servidor Flask
set "APP_PY=%BASE_DIR%app.py"
if not exist "%APP_PY%" (
  echo [ERRO] Arquivo app.py nao encontrado no diretorio do projeto.
  pause
  exit /b 1
)

echo [OK] Iniciando servidor... a pagina abrira em instantes.
start "Download Louvor CCR - Servidor" cmd /c "cd /d \"%BASE_DIR%\" && \"%VENV_DIR%\Scripts\python.exe\" \"%APP_PY%\""

REM Aguarda 2s e abre o navegador padrao
powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Sleep -Seconds 2; Start-Process 'http://127.0.0.1:5000/'"

echo Se o navegador nao abrir automaticamente, acesse: http://127.0.0.1:5000/

echo.
pause
