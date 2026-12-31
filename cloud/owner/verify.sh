#!/usr/bin/env bash
set -euo pipefail
# CI-only signing identity in a throwaway user home. Never upload signed test builds.
test "${GITHUB_ACTIONS:-}" = true
umask 077
work=$(mktemp -d "$RUNNER_TEMP/owner-update.XXXXXX")
kit="$PWD/owner-delivery"
mkdir "$kit" "$work/home"
cp owner/{Sign.java,First.cmd,Update.cmd,README.txt} "$kit/"
curl -fsSL --retry 3 --max-time 90 -o "$kit/apksig.jar" https://dl.google.com/dl/android/maven2/com/android/tools/build/apksig/8.7.3/apksig-8.7.3.jar
echo "c070ed1394629d74641aa0906f60b2ffa1ee77e6366a1f93437f59717b1aeb89  $kit/apksig.jar" | sha256sum -c -
unzip -p "$kit/apksig.jar" LICENSE > "$kit/LICENSE-apksig.txt"
cp app/build/outputs/apk/release/app-release-unsigned.apk "$kit/owner-unsigned.apk"
(cd "$kit" && sha256sum owner-unsigned.apk | cut -d' ' -f1 | tee owner.sha256)
openssl rand -hex 24 > "$work/test-password"
sign_test() {
    local name=$1 source=$2 mode=$3
    mkdir "$work/$name"
    cp "$source" "$work/$name/owner-unsigned.apk"
    cp "$kit/Sign.java" "$work/$name/"
    (cd "$work/$name"
     sha256sum owner-unsigned.apk | cut -d' ' -f1 > owner.sha256
     java -Duser.home="$work/home" -cp "$kit/apksig.jar" Sign.java "$mode" < "$work/test-password")
}
check_data() {
    adb shell am instrument -w -e class "ai.maenish.cloud.OwnerUpdateTest#$1" ai.maenish.cloud.owner.test/androidx.test.runner.AndroidJUnitRunner | tee "$work/$1.log"
    grep -F 'OK (1 test)' "$work/$1.log"
}
gradle --no-daemon -PownerUpgradeTest :app:assembleDebug :app:assembleDebugAndroidTest
sign_test baseline app/build/outputs/apk/debug/app-debug.apk first
sign_test instrumentation app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk update
sign_test current "$kit/owner-unsigned.apk" update
adb install -t "$work/baseline/Maenish-Personal.apk"
adb install -t "$work/instrumentation/Maenish-Personal.apk"
check_data saveBeforeUpdate
adb install -r "$work/current/Maenish-Personal.apk"
check_data readAfterUpdate
adb shell pm list packages | grep -Fx 'package:ai.maenish.cloud.owner'
