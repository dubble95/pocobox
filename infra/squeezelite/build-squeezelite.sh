#!/bin/sh
set -eu

BUILD_DIR="/tmp/squeezelite-build"
# 2.0.0-1612: the build currently deployed and verified on POCO F1 (aarch64 ALSA).
# Pin it so a redeploy cannot silently pick up unreviewed upstream HEAD changes.
SQUEEZELITE_COMMIT="cc7ee7c0d00bd2aa691a574a7d429d5cd13c858b"
rm -rf "${BUILD_DIR}"
git init -q "${BUILD_DIR}"
cd "${BUILD_DIR}"
git remote add origin https://github.com/ralph-irving/squeezelite.git
git fetch --depth 1 origin "${SQUEEZELITE_COMMIT}"
git checkout --detach FETCH_HEAD

# Build with ALSA backend (supports BOTH bit-perfect hw:CARD=<USB_DAC> AND -o pulse via alsa-plugins-pulse),
# plus DSD, SoXR resampling, Opus, SSL/HTTPS streaming (for TIDAL), and VISEXPORT (-v) for decoupled AEC3 reference tap
CFLAGS="-O2 -fPIC -fcommon -I/usr/include/opus" OPTS="-DDSD -DRESAMPLE -DOPUS -DSSL -DVISEXPORT" make -j"$(nproc)"
if [ "$(id -u)" -eq 0 ]; then
    install -m 0755 squeezelite /usr/local/bin/squeezelite.new
    mv -f /usr/local/bin/squeezelite.new /usr/local/bin/squeezelite
else
    sudo install -m 0755 squeezelite /usr/local/bin/squeezelite.new
    sudo mv -f /usr/local/bin/squeezelite.new /usr/local/bin/squeezelite
fi
/usr/local/bin/squeezelite -? | head -n 5
rm -rf "${BUILD_DIR}"
