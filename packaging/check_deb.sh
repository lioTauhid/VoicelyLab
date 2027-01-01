#!/usr/bin/env bash
# Install the .deb where nothing else is, and check that what it asks for is all it needs there: every part of Qt
# finds its libraries, and the app passes its own check.
#
#   docker run --rm -v "$PWD:/src:ro" ubuntu:22.04 bash /src/packaging/check_deb.sh /src/dist/voicelylab_<version>_amd64.deb
set -euo pipefail

deb=$(realpath "${1:?usage: check_deb.sh voicelylab_<version>_amd64.deb}")
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq --no-install-recommends "$deb" > /dev/null

missing=0
while IFS= read -r file; do  # not GTK's look: only a desktop that has GTK loads that one
    if ldd "$file" | grep "not found"; then
        echo "  needed by $file, and no package that the .deb asks for has it" >&2
        missing=1
    fi
done < <(find /opt/voicelylab/python/lib/python3.12/site-packages/PySide6 -name '*.so*' -not -name libqgtk3.so | sort)
[ "$missing" = 0 ]

HOME=$(mktemp -d) QT_QPA_PLATFORM=offscreen voicelylab --self-check
