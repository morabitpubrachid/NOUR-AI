# NOUR AI — phone web preview

This is a lightweight browser UI for the local llama.cpp server already tested on the Android device.

## Runtime
- Local server: `http://127.0.0.1:8080`
- Models endpoint: `GET /v1/models`
- Chat endpoint: `POST /v1/chat/completions`
- No paid API, cloud inference, or API key is used.

The static page can be published with GitHub Pages, but the model is **not** hosted by GitHub Pages. The browser must be able to reach the llama-server running locally on the same phone. If Android Chrome blocks local-network requests, this preview will show a connection error; it does not imply the model itself is broken.

Open `index.html` from a static host, set the local endpoint if needed, then tap “اختبار الاتصال”.
