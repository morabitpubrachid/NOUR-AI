#!/usr/bin/env bash
# Builds a debug APK with Debian/Ubuntu packages only:
#   apt install default-jdk-headless aapt dalvik-exchange apksigner zipalign android-sdk-platform-23
set -euo pipefail
cd "$(dirname "$0")"
JAR="${ANDROID_JAR:-/usr/lib/android-sdk/platforms/android-23/android.jar}"
rm -rf build && mkdir -p build/classes
javac -source 8 -target 8 -nowarn -encoding UTF-8 -bootclasspath "$JAR" -d build/classes $(find src -name '*.java')
dalvik-exchange --dex --min-sdk-version=26 --output=build/classes.dex build/classes
aapt package -f -M AndroidManifest.xml -S res -I "$JAR" -F build/unsigned.apk
(cd build && aapt add unsigned.apk classes.dex >/dev/null)
zipalign -f 4 build/unsigned.apk build/aligned.apk
KEY="${KEYSTORE:-$HOME/.nour-debug.keystore}"
[ -f "$KEY" ] || keytool -genkeypair -keystore "$KEY" -storepass android -keypass android -alias nour -keyalg RSA -validity 10000 -dname CN=NOUR
apksigner sign --ks "$KEY" --ks-pass pass:android --out build/nour-ai.apk build/aligned.apk
apksigner verify build/nour-ai.apk
echo "built $(pwd)/build/nour-ai.apk"
