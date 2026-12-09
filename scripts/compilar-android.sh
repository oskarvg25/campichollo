#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export CI=1
npm ci
npm test
npx expo prebuild --platform android --no-install
(cd android && ./gradlew :app:assembleRelease --no-daemon -PreactNativeArchitectures=arm64-v8a,armeabi-v7a)
mkdir -p dist
cp android/app/build/outputs/apk/release/app-release.apk dist/Campichollo.apk
sha256sum dist/Campichollo.apk > dist/SHA256SUMS.txt
