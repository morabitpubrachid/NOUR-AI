#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
SERVER="${NOUR_LLAMA_SERVER:-$HOME/nour-ai/llama.cpp/build/bin/llama-server}"
if [ ! -x "$SERVER" ]; then echo "llama-server غير موجود: $SERVER"; exit 1; fi
if ! python3 -c 'import urllib.request;urllib.request.urlopen("http://127.0.0.1:8080/v1/models",timeout=2)' >/dev/null 2>&1; then
 mkdir -p "$HOME/nour-ai"
 if [ -n "${NOUR_HF:-}" ]; then
  SOURCE=(-hf "$NOUR_HF")
 elif [ -n "${NOUR_MODEL:-}" ]; then
  if [ ! -f "$NOUR_MODEL" ]; then echo "ملف النموذج غير موجود: $NOUR_MODEL"; exit 1; fi
  SOURCE=(-m "$NOUR_MODEL")
 else
  AUTO_MODEL="$(python3 "$ROOT/models.py" --repo-only)" || { echo "تعذر اختيار نموذج مناسب لذاكرة الجهاز"; exit 1; }
  echo "النموذج المختار تلقائياً حسب RAM: $AUTO_MODEL"
  SOURCE=(-hf "$AUTO_MODEL")
 fi
 "$SERVER" "${SOURCE[@]}" --jinja --host 127.0.0.1 --port 8080 -c "${NOUR_CTX:-8192}" -t 4 > "$HOME/nour-ai/llama-server.log" 2>&1 &
 PID=$!
 trap 'kill "$PID" 2>/dev/null || true' EXIT INT TERM
 echo "جاري تحميل النموذج المحلي..."
 READY=0
 for i in $(seq 1 "${NOUR_WAIT:-900}"); do
  if python3 -c 'import urllib.request;urllib.request.urlopen("http://127.0.0.1:8080/v1/models",timeout=2)' >/dev/null 2>&1; then READY=1; break; fi
  kill -0 "$PID" 2>/dev/null || break
  sleep 2
 done
 if [ "$READY" -ne 1 ]; then echo "فشل تشغيل النموذج. راجع ~/nour-ai/llama-server.log"; exit 1; fi
fi
cd "$ROOT"
python3 server.py
