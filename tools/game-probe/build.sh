#!/usr/bin/env bash
# Run from the built Android source tree in WSL. Never use release keys.
set -euo pipefail
umask 077
src=$(cd "$(dirname "$0")" && pwd)
export JAVA_HOME=$PWD/prebuilts/jdk/jdk21/linux-x86
export PATH="$JAVA_HOME/bin:$PATH"
bin=$PWD/out/host/linux-x86/bin
api=$PWD/prebuilts/sdk/current/public/android.jar
test -r "$api" && test -x "$bin/aapt2" && test -x "$bin/d8" || exit 2
mkdir -p "$HOME/sagit-logs"
test "$(findmnt -T "$HOME/sagit-logs" -n -o FSTYPE)" = ext4
out=$(mktemp -d "$HOME/sagit-logs/game-probe.XXXXXXXX")
cd "$out"
trap 'rm -f "$out/probe.p12" "$out/password"' EXIT
mkdir classes dex
javac --release 11 -cp "$api" -d classes "$src/ProbeActivity.java"
"$bin/d8" --min-api 33 --lib "$api" --output dex classes/org/sagit/qa/gameprobe/*.class
"$bin/aapt2" link -I "$api" --manifest "$src/AndroidManifest.xml" -o raw.apk
zip -q -j raw.apk dex/classes.dex
"$bin/zipalign" -f 4 raw.apk aligned.apk
openssl rand -hex 24 >password
keytool -genkeypair -keystore probe.p12 -alias offline-probe -storetype PKCS12 \
    -storepass:file password -keypass:file password -keyalg RSA -keysize 2048 \
    -validity 3 -dname 'CN=Sagit QA'
"$bin/apksigner" sign --ks probe.p12 --ks-pass file:password --out probe.apk aligned.apk
"$bin/apksigner" verify --verbose probe.apk
"$bin/aapt2" dump badging probe.apk >badging.txt
grep -Fq "package: name='org.sagit.qa.gameprobe'" badging.txt
grep -Fq "launchable-activity: name='org.sagit.qa.gameprobe.ProbeActivity'" badging.txt
if grep -q '^uses-permission' badging.txt; then exit 3; fi
"$bin/aapt2" dump xmltree probe.apk --file AndroidManifest.xml >manifest.txt
grep -E 'android:appCategory.*=(0x0+|0)$' manifest.txt
pwd
sha256sum probe.apk
