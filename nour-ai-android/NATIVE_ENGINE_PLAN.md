# NOUR AI native Android inference migration

Status: engineering plan; **not yet integrated or shipped**.

## Verified current state

- The phone app is Java in `nour-ai-android/src/com/nour/ai`.
- It is currently built by `nour-ai-android/build.sh` with direct `javac`, D8 and AAPT; it is not a Gradle/NDK project.
- `MainActivity` and `NourService` currently call an OpenAI-compatible HTTP endpoint, default `http://127.0.0.1:8080`.
- The current APK therefore depends on a separately running model server. It does not contain llama.cpp or Qwen weights.
- The current manifest uses minSdk 26 / targetSdk 34 and permits cleartext for the loopback HTTP server.
- Existing functionality to preserve: chat history, attachment reading, TTS/speech input, task planning, accessibility approvals, encrypted Vault storage (Android Keystore), and optional TLS-pinned computer pairing.

## Upstream native reference

The official `ggml-org/llama.cpp` repository contains an Android example under `examples/llama.android`. Its `lib` module demonstrates:
- Android Gradle externalNativeBuild with CMake and NDK;
- JNI loading and calling the llama.cpp C/C++ APIs;
- GGUF model loading from an app-accessible file path;
- CPU backend loading from Android's native library directory.

Reference: https://github.com/ggml-org/llama.cpp/tree/master/examples/llama.android

The upstream example is a reference implementation, not a drop-in dependency: its sample app/module uses newer Android build settings than NOUR's current minSdk and needs compatibility review.

## Target architecture

1. **Build migration:** introduce Gradle + Android Gradle Plugin + NDK/CMake while retaining applicationId/package `com.nour.ai`, the existing Java source tree, manifest components, resource files and debug signing continuity. Keep minSdk 26 unless an upstream/native dependency demonstrably forces a higher floor.
2. **Native module:** integrate a reviewed, immutable llama.cpp revision and expose a small Java JNI facade: initialize backend, load GGUF, generate response, cancel generation, unload model, shutdown backend. Serialize all native calls on one worker thread; never run inference on the UI thread.
3. **Model manager:** download a selected openly licensed Qwen GGUF from its canonical publisher over HTTPS into app-private storage. Show byte progress; support cancellation and safe retry; check free disk space; download to a temporary file; verify a published SHA-256; atomically rename only after verification; retain the model across app restarts; offer explicit delete/re-download.
4. **Runtime lifecycle:** load the model on demand, release it on explicit unload / memory pressure, and recover gracefully after interruption. Do not launch a localhost daemon or require Termux.
5. **App integration:** route ordinary chat and the task agent's model requests through one inference interface. Keep configured HTTPS Cloud and paired-computer modes optional; never silently switch to a paid provider. Preserve user approval gates for phone/computer actions.
6. **Validation:** CI must build arm64-v8a native libraries and the APK. Emulator tests may use x86_64 native builds where supported. Add a real-GGUF inference smoke test that runs fully inside the Android process and proves a non-empty answer appears in the chat UI. A Docker-hosted llama-server test is useful only as a separate HTTP compatibility test and must never be described as on-device inference.

## Current CI evidence and test gap

Commit `1d2a482212f3b29e0279a589791a16e1dfa3ff9a`:
- Android build + emulator workflow passed.
- Python/core test workflow passed.
- The workflow named `Real Qwen on Android emulator` did **not** run Qwen inside Android: it starts `ghcr.io/ggml-org/llama.cpp:server` in a Docker container on the runner, then the emulator talks to that server.
- That Qwen run did load the model and produced generation output in server logs, but its end-to-end task test failed because the final task answer was not found in the visible NOUR chat UI after the wait window. This is a UI/result-delivery failure, not proof that native Android inference works.

## Completion criteria

Do not remove the Termux instructions or publish a replacement APK as the one-app release until all are true:
- Gradle/NDK build is reproducible from a clean CI runner.
- The installed APK contains the native llama.cpp libraries for arm64-v8a.
- NOUR downloads and verifies the model itself.
- A prompt generates a real answer with the model loaded inside the NOUR process, with no Termux, localhost server, external API key, subscription or paid service.
- Chat and task workflows still pass their approval/security tests.
- The exact tested APK artifact and commit are recorded.

Free-only constraint: use GitHub Actions within available free quotas, open-source tooling and public model distribution; do not enable billing or use paid inference services.
