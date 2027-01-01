# Staged Android Gradle migration

This repository currently retains the legacy `build.sh` path while the new Gradle build is validated independently.

## Build the Java app with Gradle

From this directory, with JDK 17 and Android SDK platform 35 installed:

```sh
gradle --no-daemon assembleDebug
```

The Gradle configuration deliberately reuses the existing `AndroidManifest.xml`, `src/` Java tree and `res/` resources. It keeps package/application ID `com.nour.ai`, minSdk 26 and targetSdk 34. It does not yet add native libraries or change inference routing.

## Next migration gate

Only after the Gradle APK builds and passes the same emulator checks should the project add:
- pinned llama.cpp source and Android NDK/CMake;
- a JNI wrapper and serialized inference executor;
- in-app GGUF download, checksum verification and private storage;
- native on-device model tests.

The legacy `build.sh` and existing workflows remain available until the new path is proven equivalent. This Gradle validation workflow is additive and does not publish a release APK.
