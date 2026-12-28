#!/bin/bash
# Build "VoicelyLab.app" in the project folder. Needs Apple's command line tools.
set -euo pipefail
cd "$(dirname "$0")/.."
name=$(sed -n 's/^APP_NAME = "\(.*\)".*/\1/p' kontholab/__init__.py)
version=$(sed -n 's/^__version__ = "\(.*\)".*/\1/p' kontholab/__init__.py)
app="$name.app"
rm -rf "$app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
clang -O2 -Wall -Wextra -arch arm64 -mmacosx-version-min=13.0 packaging/mac_launcher.c -o "$app/Contents/MacOS/KonthoLab"
cp packaging/icon.icns "$app/Contents/Resources/icon.icns"
cat > "$app/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key><string>$name</string>
    <key>CFBundleDisplayName</key><string>$name</string>
    <key>CFBundleIdentifier</key><string>local.kontholab.app</string>
    <key>CFBundleExecutable</key><string>KonthoLab</string>
    <key>CFBundleIconFile</key><string>icon</string>
    <key>CFBundlePackageType</key><string>APPL</string>
    <key>CFBundleShortVersionString</key><string>$version</string>
    <key>CFBundleVersion</key><string>$version</string>
    <key>LSMinimumSystemVersion</key><string>13.0</string>
    <key>LSApplicationCategoryType</key><string>public.app-category.utilities</string>
    <key>NSHighResolutionCapable</key><true/>
    <key>NSMicrophoneUsageDescription</key>
    <string>To record the voice you want to clone. Recordings stay on this Mac.</string>
    <key>NSDocumentsFolderUsageDescription</key><string>The app's own files are in this folder.</string>
    <key>NSDesktopFolderUsageDescription</key><string>The app's own files are in this folder.</string>
    <key>NSDownloadsFolderUsageDescription</key><string>The app's own files are in this folder.</string>
</dict>
</plist>
PLIST
codesign --force --sign - "$app"
echo "Built $app"
