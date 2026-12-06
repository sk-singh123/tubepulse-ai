$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$taskPython = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $taskPython)) { throw 'Run the README installation steps first.' }
Start-Process -FilePath $taskPython -ArgumentList '-m','uvicorn','apps.api.main:app','--host','127.0.0.1','--port','8000' -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -RedirectStandardOutput 'data/api.log' -RedirectStandardError 'data/api-error.log'
Start-Process -FilePath $taskPython -ArgumentList '-m','streamlit','run','apps/dashboard/app.py','--server.headless=true','--server.address=127.0.0.1' -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -RedirectStandardOutput 'data/dashboard.log' -RedirectStandardError 'data/dashboard-error.log'
Write-Host 'Open http://127.0.0.1:8501. Logs are in data/.'
