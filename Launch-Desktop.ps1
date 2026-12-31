$ErrorActionPreference='Stop'
$env:TEMP='D:\ToolCache\Temp';$env:TMP=$env:TEMP;$env:PYTHONDONTWRITEBYTECODE='1'
& 'D:\Anaconda\python.exe' -B (Join-Path $PSScriptRoot 'desktop.py') @args
