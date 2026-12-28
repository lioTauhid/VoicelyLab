#!/bin/bash
# First start on a Mac (M series): installs what the app needs, then opens it. Safe to run again.
cd "$(dirname "$0")" || exit 1
export PATH="$HOME/.local/bin:/opt/homebrew/bin:$PATH"

if [ "$(uname -m)" != "arm64" ]; then
    echo "This app needs a Mac with an Apple M-series chip."
    exit 1
fi
if ! command -v uv >/dev/null; then
    echo "Installing uv, the Python installer this app uses…"
    curl -LsSf https://astral.sh/uv/install.sh | sh || exit 1
fi

echo "Installing the app's parts (about 400 MB to download the first time)…"
export UV_HTTP_TIMEOUT=120
for attempt in 1 2 3 4 5; do
    uv sync --frozen --no-dev && ready=yes && break
    echo "The connection dropped. Trying again…"
    sleep 3
done
if [ -z "$ready" ]; then
    echo "The setup did not finish. Check the internet connection and open this file again."
    exit 1
fi

app=$(ls -d ./*.app 2>/dev/null | head -1)
if [ -z "$app" ]; then
    packaging/build_mac_app.sh || exit 1
    app=$(ls -d ./*.app | head -1)
fi
# A copied or downloaded folder is marked as "from the internet", which blocks the app.
xattr -dr com.apple.quarantine "$app" 2>/dev/null
open "$app"
echo "Done. From now on, open $(basename "$app") directly."
