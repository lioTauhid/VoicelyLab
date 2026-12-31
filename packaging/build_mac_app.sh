#!/bin/bash
# Build "VoicelyLab.app". Needs Apple's command line tools.
#
#   packaging/build_mac_app.sh               in the project folder: a tiny app that runs what is in this folder
#   packaging/build_mac_app.sh --standalone  in dist: an app to hand on, and the same as a .zip. Inside are Python,
#                                            the app's sources and what its window needs; the runtime and the
#                                            models are downloaded at its first start. Needs uv.
set -euo pipefail
cd "$(dirname "$0")/.."
name=$(sed -n 's/^APP_NAME = "\(.*\)".*/\1/p' kontholab/__init__.py)
version=$(sed -n 's/^__version__ = "\(.*\)".*/\1/p' kontholab/__init__.py)
system=14.0  # the oldest macOS that Qt and NumPy run on
app="$name.app"
if [ "${1:-}" = "--standalone" ]; then app="dist/$name.app"; fi
rm -rf "$app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
clang -O2 -Wall -Wextra -arch arm64 -mmacosx-version-min=$system packaging/mac_launcher.c -o "$app/Contents/MacOS/KonthoLab"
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
    <key>LSMinimumSystemVersion</key><string>$system</string>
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

fill() {  # put everything inside that the project folder gives to the other kind
    local inside="$PWD/$app/Contents/Resources" base from to file
    work=$(mktemp -d)
    trap 'rm -rf "$work"' EXIT
    UV_PROJECT_ENVIRONMENT="$work/env" uv sync --quiet --frozen --no-default-groups
    base=$(cd "$(sed -n 's/^home = //p' "$work/env/pyvenv.cfg")/.." && pwd -P)

    # Python, without what is only for writing programs. Its files name the folder it was installed in.
    mkdir -p "$inside/python/bin" "$inside/python/lib"
    cp "$base/bin/python3.12" "$inside/python/bin/"
    cp "$base/lib/libpython3.12.dylib" "$inside/python/lib/"
    rsync -a --exclude __pycache__ --exclude site-packages --exclude idlelib --exclude tkinter --exclude turtledemo \
        --exclude ensurepip --exclude lib2to3 --exclude 'config-3.12-*' "$base/lib/python3.12" "$inside/python/lib/"
    sed -i '' "s|$base|/python|g" "$inside"/python/lib/python3.12/_sysconfigdata_*.py

    # The libraries of the window. Of Qt, only the parts that it uses.
    from="$work/env/lib/python3.12/site-packages" to="$inside/python/lib/python3.12/site-packages"
    rsync -a --exclude __pycache__ --exclude '/_virtualenv.*' --exclude /PySide6 "$from/" "$to/"
    mkdir "$to/PySide6"
    (
        cd "$from/PySide6"
        tar -c --exclude __pycache__ __init__.py _config.py _git_pyside_version.py support libpyside6.abi3.*.dylib \
            Qt{Core,Gui,Widgets,Svg}.abi3.so Qt/lib/Qt{Core,Gui,Widgets,Svg,DBus}.framework \
            Qt/plugins/platforms/libqcocoa.dylib Qt/plugins/styles
    ) | tar -x -C "$to/PySide6"
    find "$to/PySide6" "$to/shiboken6" -type f -size +16k | while read -r file; do  # drop what is for Intel Macs
        if [[ $(lipo -archs "$file" 2>/dev/null) == *\ * ]]; then lipo "$file" -thin arm64 -output "$file"; fi
    done

    rsync -a --exclude __pycache__ --exclude .DS_Store kontholab "$inside/"
    # Compiled now: the app may not change itself later, or macOS would call it damaged.
    "$inside/python/bin/python3.12" -m compileall -q -j 0 --invalidation-mode unchecked-hash -s "$inside" \
        "$inside/python/lib/python3.12" "$inside/kontholab"
}

if [ "${1:-}" = "--standalone" ]; then fill; fi
codesign --force --sign - "$app"
echo "Built $app ($(du -sh "$app" | cut -f1 | tr -d ' '))"
if [ "${1:-}" = "--standalone" ]; then
    ditto -c -k --keepParent "$app" "dist/$name-$version-mac.zip"
    echo "Built dist/$name-$version-mac.zip ($(du -sh "dist/$name-$version-mac.zip" | cut -f1 | tr -d ' '))"
fi
