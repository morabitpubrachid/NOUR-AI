#!/usr/bin/env bash
# Builds a debug APK without the in-app model engine (the Gradle build adds it; see .github/workflows).
# Needs the Android SDK: ANDROID_HOME with platform 34 and build-tools.
set -euo pipefail
cd "$(dirname "$0")"
rm -rf build && mkdir -p build/classes
cp -r res AndroidManifest.xml build/
JAR="${ANDROID_HOME:?set ANDROID_HOME to the Android SDK}/platforms/android-34/android.jar"
TOOLS=$(ls -d "$ANDROID_HOME"/build-tools/* | sort -V | tail -1)
javac -source 8 -target 8 -nowarn -encoding UTF-8 -classpath "$JAR" -d build/classes $(find src -name '*.java')
"$TOOLS/d8" --min-api 26 --lib "$JAR" --output build $(find build/classes -name '*.class')
"$TOOLS/aapt2" compile --dir build/res -o build/res.zip
"$TOOLS/aapt2" link -I "$JAR" --manifest build/AndroidManifest.xml -o build/unsigned.apk build/res.zip
(cd build && zip -q unsigned.apk classes.dex)
PATH="$TOOLS:$PATH"
zipalign -f 4 build/unsigned.apk build/aligned.apk
KEY="${KEYSTORE:-$HOME/.nour-debug.keystore}"
[ -f "$KEY" ] || keytool -genkeypair -keystore "$KEY" -storepass android -keypass android -alias nour -keyalg RSA -validity 10000 -dname CN=NOUR
apksigner sign --ks "$KEY" --ks-pass pass:android --out build/nour-ai.apk build/aligned.apk
apksigner verify build/nour-ai.apk
echo "built $(pwd)/build/nour-ai.apk"
