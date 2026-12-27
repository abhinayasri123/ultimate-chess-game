@echo off
title Ultimate Chess Battle - Web Server
cd /d "%~dp0"
echo Starting local web server at http://localhost:8080 ...
echo Press Ctrl+C in this window to stop the server.
start "" "http://localhost:8080"
python -m http.server 8080 --directory web
