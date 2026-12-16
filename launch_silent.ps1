Get-Process pythonw, python, luajit -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Milliseconds 400
Start-Process -WindowStyle Hidden -FilePath "uv" -ArgumentList "--directory","C:\PoE2-AI\pob-mcp","run","pythonw","C:\PoE2-AI\poe2_web.py"
