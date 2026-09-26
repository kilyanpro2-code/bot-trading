@echo off
rem Lanceur de la tache planifiee.
rem Chemins relatifs au dossier de ce fichier : ne depend d aucun dossier de depart.
rem La sortie est AJOUTEE a la fin de bot.log, avec la date avant chaque lancement.
rem Le code de sortie de Python est transmis au Planificateur (LastTaskResult).
set PYTHONUTF8=1
cd /d "%~dp0"
echo ===== %date% %time% ===== >> "%~dp0bot.log"
"%~dp0.venv\Scripts\python.exe" "%~dp0main.py" %* >> "%~dp0bot.log" 2>&1
exit /b %errorlevel%
