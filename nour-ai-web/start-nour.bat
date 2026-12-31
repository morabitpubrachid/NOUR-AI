@echo off
rem Windows: start your llama.cpp or Ollama server first. For Ollama: set NOUR_LLM_URL=http://127.0.0.1:11434 and NOUR_MODEL_NAME
cd /d "%~dp0"
set PYTHONUTF8=1
py -m pip install --quiet pywinauto playwright cryptography pillow qrcode faster-whisper "av<19"
py server.py
pause
