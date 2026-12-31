#!/usr/bin/env bash
# Builds a debug APK.
# With the Android SDK (ANDROID_HOME, platform 34): full build, including screen pictures.
# Without it, from Debian/Ubuntu packages (no screen pictures):
#   apt install default-jdk-headless aapt dalvik-exchange apksigner zipalign android-sdk-platform-23
set -euo pipefail
cd "$(dirname "$0")"
rm -rf build && mkdir -p build/classes
cp -r res AndroidManifest.xml build/
if [ -n "${ANDROID_HOME:-}" ] && [ -f "$ANDROID_HOME/platforms/android-34/android.jar" ]; then
	JAR="$ANDROID_HOME/platforms/android-34/android.jar"
	TOOLS=$(ls -d "$ANDROID_HOME"/build-tools/* | sort -V | tail -1)
	sed -i 's/android:canRetrieveWindowContent="true"/android:canRetrieveWindowContent="true" android:canTakeScreenshot="true"/' build/res/xml/accessibility.xml
	javac -source 8 -target 8 -nowarn -encoding UTF-8 -classpath "$JAR" -d build/classes $(find src -name '*.java')
	"$TOOLS/d8" --min-api 26 --lib "$JAR" --output build $(find build/classes -name '*.class')
	"$TOOLS/aapt2" compile --dir build/res -o build/res.zip
	"$TOOLS/aapt2" link -I "$JAR" --manifest build/AndroidManifest.xml -o build/unsigned.apk build/res.zip
	(cd build && zip -q unsigned.apk classes.dex)
	PATH="$TOOLS:$PATH"
else
	JAR="${ANDROID_JAR:-/usr/lib/android-sdk/platforms/android-23/android.jar}"
	javac -source 8 -target 8 -nowarn -encoding UTF-8 -bootclasspath "$JAR" -d build/classes $(find src -name '*.java')
	dalvik-exchange --dex --min-sdk-version=26 --output=build/classes.dex build/classes
	aapt package -f -M build/AndroidManifest.xml -S build/res -I "$JAR" -F build/unsigned.apk
	(cd build && aapt add unsigned.apk classes.dex >/dev/null)
fi
zipalign -f 4 build/unsigned.apk build/aligned.apk
KEY="${KEYSTORE:-$HOME/.nour-debug.keystore}"
[ -f "$KEY" ] || keytool -genkeypair -keystore "$KEY" -storepass android -keypass android -alias nour -keyalg RSA -validity 10000 -dname CN=NOUR
apksigner sign --ks "$KEY" --ks-pass pass:android --out build/nour-ai.apk build/aligned.apk
apksigner verify build/nour-ai.apk
echo "built $(pwd)/build/nour-ai.apk"
