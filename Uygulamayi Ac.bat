@echo off
rem Uygulamayi Edge ile ayri pencerede acar. Edge yoksa varsayilan tarayicida acar.
set "SAYFA=%~dp0index.html"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$u = ([Uri]$env:SAYFA).AbsoluteUri; try { Start-Process msedge -ArgumentList ('--app=' + $u), '--window-size=1280,820' -ErrorAction Stop } catch { Start-Process $env:SAYFA }"
