#!/usr/bin/env bash
set -euo pipefail

HOST="${1:-pocobox}"
REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"

# Use the git commit count as the UI build number so it auto-increments on every deploy.
UI_VERSION="$(git -C "${REPO_DIR}" rev-list --count HEAD)"

echo "==> Deploying PocoBox full stack (Phases 1-4) to ${HOST}... (UI_VERSION=${UI_VERSION})"

if [[ "${SKIP_TESTS:-0}" != "1" ]]; then
  TEST_PYTHON="${REPO_DIR}/.venv/bin/python"
  [[ -x "${TEST_PYTHON}" ]] || TEST_PYTHON="python3"
  echo "==> Running offline unit tests with ${TEST_PYTHON} (set SKIP_TESTS=1 to skip)..."
  (cd "${REPO_DIR}" && "${TEST_PYTHON}" -m unittest discover -s tests -p "test_*.py")
fi

ssh "${HOST}" 'mkdir -p /tmp/pocobox-deploy/voice_control /tmp/pocobox-deploy/stt'

scp "${REPO_DIR}/infra/lms/docker-compose.yml" "${HOST}:/tmp/pocobox-deploy/"
scp -r "${REPO_DIR}"/infra/stt/* "${HOST}:/tmp/pocobox-deploy/stt/"
scp "${REPO_DIR}/infra/audio/pocobox-pulseaudio.service" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/audio/99-pocobox-no-autospawn.conf" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/audio/pocobox_aec3.cpp" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/audio/build-aec3.sh" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/squeezelite/squeezelite.env" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/squeezelite/pocobox-squeezelite.service" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/squeezelite/build-squeezelite.sh" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/usb-dac/dac-autoplay.env" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/usb-dac/pocobox-dac-autoplay.service" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/usb-dac/patch-usb-host-dtb.sh" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/usb-dac/restore-usb-peripheral-dtb.sh" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/voice/voice.env.example" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/voice/requirements.txt" "${HOST}:/tmp/pocobox-deploy/edge-tts-requirements.txt"
scp "${REPO_DIR}/infra/voice/pocobox-voice.service" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/voice/pocobox-llama.service" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/voice/pocobox-voice.desktop" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/system/99-pocobox-no-powersave.conf" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/system/99-pocobox-nosuspend.conf" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/system/55_pocobox.nft" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/system/setup-tailscale.sh" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/system/99-pocobox-journald.conf" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/display/pocobox_cage_touch.c" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/display/build-cage-touch.sh" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/display/greetd-kiosk.toml" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/display/display.env" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/display/pocobox-kiosk-start.sh" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/display/policies.json" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/display/pocobox-autorotate.py" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/display/pocobox-autorotate.service" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/display/pocobox-backlight.py" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/display/pocobox-backlight.service" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/display/99-pocobox-kiosk.conf" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/display/95-pocobox-touchscreen.rules" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/infra/display/restore-phosh-display.sh" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/services/lms_client/lms_client.py" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/services/usb_dac_autoplay/pocobox_dac_autoplay.py" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}/tests/run_wake_regression.py" "${HOST}:/tmp/pocobox-deploy/"
scp "${REPO_DIR}"/services/voice_control/*.py "${HOST}:/tmp/pocobox-deploy/voice_control/"
scp -r "${REPO_DIR}/services/voice_control/assets" "${HOST}:/tmp/pocobox-deploy/voice_control/"

# Write the remote setup script to a local temp file, then scp and execute it.
# This avoids the quoting/escaping nightmare of passing a multi-line script
# through ssh 'sudo sh -c "..."' (nested double quotes in sed/heredocs break it).
REMOTE_SCRIPT="$(mktemp)"
cat > "${REMOTE_SCRIPT}" << 'REMOTE_SCRIPT_EOF'
set -eu
SRC=/tmp/pocobox-deploy
UI_VERSION_PLACEHOLDER

# Reject malformed configuration before replacing any installed files or
# restarting services. These checks only read the staged deployment inputs.
python3 -m compileall -q -f "${SRC}"
python3 -m json.tool "${SRC}/policies.json" >/dev/null
python3 -m pip install --break-system-packages --no-deps --require-hashes -r "${SRC}/edge-tts-requirements.txt"
if command -v docker >/dev/null 2>&1; then
  docker compose -f "${SRC}/docker-compose.yml" config -q
  docker compose -f "${SRC}/stt/docker-compose.yml" config -q
fi
systemd-analyze verify "${SRC}"/pocobox-*.service

mkdir -p /srv/pocobox/lms/config /srv/pocobox/lms/music /srv/pocobox/lms/playlist /srv/pocobox/stt /srv/pocobox/bin/voice_control/assets /srv/pocobox/logs/wake_clips /srv/pocobox/logs/command_clips /etc/pocobox /var/lib/pocobox /etc/NetworkManager/conf.d /etc/systemd/sleep.conf.d /etc/systemd/system/greetd.service.d /etc/systemd/journald.conf.d /etc/pulse/client.conf.d /etc/firefox/policies /home/user/.local/share/applications
chown user:user /var/lib/pocobox

install -m 0644 "${SRC}/docker-compose.yml" /srv/pocobox/lms/docker-compose.yml
install -m 0644 "${SRC}/stt/Dockerfile" /srv/pocobox/stt/Dockerfile
install -m 0644 "${SRC}/stt/docker-compose.yml" /srv/pocobox/stt/docker-compose.yml
install -m 0644 "${SRC}/stt/SHA256SUMS" /srv/pocobox/stt/SHA256SUMS
install -m 0644 "${SRC}/stt/requirements.txt" /srv/pocobox/stt/requirements.txt
install -m 0644 "${SRC}/edge-tts-requirements.txt" /srv/pocobox/stt/edge-tts-requirements.txt
install -m 0755 "${SRC}/stt/stt_server.py" /srv/pocobox/stt/stt_server.py
install -m 0755 "${SRC}/build-squeezelite.sh" /srv/pocobox/bin/build-squeezelite.sh
install -m 0644 "${SRC}/pocobox_aec3.cpp" /srv/pocobox/bin/pocobox_aec3.cpp
install -m 0755 "${SRC}/build-aec3.sh" /srv/pocobox/bin/build-aec3.sh
install -m 0755 "${SRC}/patch-usb-host-dtb.sh" /srv/pocobox/bin/patch-usb-host-dtb.sh
install -m 0755 "${SRC}/restore-usb-peripheral-dtb.sh" /srv/pocobox/bin/restore-usb-peripheral-dtb.sh
install -m 0644 "${SRC}/pocobox_cage_touch.c" /srv/pocobox/bin/pocobox_cage_touch.c
install -m 0755 "${SRC}/build-cage-touch.sh" /srv/pocobox/bin/build-cage-touch.sh
install -m 0755 "${SRC}/pocobox-kiosk-start.sh" /srv/pocobox/bin/pocobox-kiosk-start.sh
install -m 0755 "${SRC}/pocobox-autorotate.py" /srv/pocobox/bin/pocobox-autorotate.py
install -m 0755 "${SRC}/pocobox-backlight.py" /srv/pocobox/bin/pocobox-backlight.py
install -m 0755 "${SRC}/restore-phosh-display.sh" /srv/pocobox/bin/restore-phosh-display.sh
install -m 0755 "${SRC}/setup-tailscale.sh" /srv/pocobox/bin/setup-tailscale.sh
install -m 0755 "${SRC}/lms_client.py" /srv/pocobox/bin/lms_client.py
install -m 0755 "${SRC}/pocobox_dac_autoplay.py" /srv/pocobox/bin/pocobox_dac_autoplay.py
install -m 0755 "${SRC}/run_wake_regression.py" /srv/pocobox/bin/run_wake_regression.py
install -m 0644 ${SRC}/voice_control/*.py /srv/pocobox/bin/voice_control/
install -m 0644 ${SRC}/voice_control/assets/* /srv/pocobox/bin/voice_control/assets/
chmod +x /srv/pocobox/bin/voice_control/daemon.py /srv/pocobox/bin/voice_control/cli.py

ln -sf /srv/pocobox/bin/lms_client.py /usr/local/bin/pocobox-lms
ln -sf /srv/pocobox/bin/voice_control/cli.py /usr/local/bin/pocobox-voice

[ -f /etc/pocobox/squeezelite.env ] || install -m 0644 "${SRC}/squeezelite.env" /etc/pocobox/squeezelite.env
[ -f /etc/pocobox/dac-autoplay.env ] || install -m 0644 "${SRC}/dac-autoplay.env" /etc/pocobox/dac-autoplay.env
[ -f /etc/pocobox/display.env ] || install -m 0644 "${SRC}/display.env" /etc/pocobox/display.env
grep -q "DISPLAY_ROTATION" /etc/pocobox/display.env 2>/dev/null || cat << "DISP_EOF" >> /etc/pocobox/display.env

# Screen rotation: auto (accelerometer via iio-sensor-proxy), or fixed normal|90|180|270
DISPLAY_ROTATION=auto
DISPLAY_POWER_MODE=auto
DISPLAY_IDLE_OFF_SEC=10
DISPLAY_TOUCH_WAKE_SEC=15
DISP_EOF
[ -f /etc/pocobox/voice.env ] || install -m 0600 -o user -g user "${SRC}/voice.env.example" /etc/pocobox/voice.env
grep -q "ENABLE_LOCAL_LLM" /etc/pocobox/voice.env 2>/dev/null || cat << "ENV_EOF" >> /etc/pocobox/voice.env

# Tier 3: Local SLM (Qwen2.5-0.5B via llama-server on Kryo CPU)
ENABLE_LOCAL_LLM=1
LOCAL_LLM_URL=http://127.0.0.1:8767
LOCAL_LLM_TIMEOUT=3.5
ENV_EOF

# Set UI_VERSION from git commit count (auto-increments on every deploy)
if grep -q "^POCOBOX_UI_VERSION=" /etc/pocobox/voice.env 2>/dev/null; then
    sed -i "s/^POCOBOX_UI_VERSION=.*/POCOBOX_UI_VERSION=${UI_VERSION}/" /etc/pocobox/voice.env
else
    echo "POCOBOX_UI_VERSION=${UI_VERSION}" >> /etc/pocobox/voice.env
fi

# Keep early low-battery warnings, but use the upstream 3% emergency threshold.
# A 15% action threshold repeatedly powered off the device while it was charging
# through 12-15%, preventing the battery from recovering across reboots.
if [ -f /etc/UPower/UPower.conf ]; then
    sed -i -E 's/^#?PercentageLow=.*/PercentageLow=25/; s/^#?PercentageCritical=.*/PercentageCritical=20/; s/^#?PercentageAction=.*/PercentageAction=3/' /etc/UPower/UPower.conf
    systemctl try-restart upower.service 2>/dev/null || true
fi
install -m 0644 "${SRC}/greetd-kiosk.toml" /etc/pocobox/greetd-kiosk.toml
python3 - "${SRC}/policies.json" <<'PY'
import json
import os
from pathlib import Path
import sys

base_path = Path("/usr/lib/firefox-esr/distribution/policies.json")
out_path = Path("/etc/firefox/policies/policies.json")
base = json.loads(base_path.read_text()) if base_path.exists() else {"policies": {}}
overlay = json.loads(Path(sys.argv[1]).read_text())
merged = dict(base)
merged["policies"] = {**base.get("policies", {}), **overlay["policies"]}
tmp_path = out_path.with_suffix(".json.tmp")
tmp_path.write_text(json.dumps(merged, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
os.chmod(tmp_path, 0o644)
os.replace(tmp_path, out_path)
PY

install -m 0644 "${SRC}/pocobox-pulseaudio.service" /etc/systemd/system/pocobox-pulseaudio.service
install -m 0644 "${SRC}/99-pocobox-no-autospawn.conf" /etc/pulse/client.conf.d/99-pocobox-no-autospawn.conf
install -m 0644 "${SRC}/pocobox-squeezelite.service" /etc/systemd/system/pocobox-squeezelite.service
install -m 0644 "${SRC}/pocobox-dac-autoplay.service" /etc/systemd/system/pocobox-dac-autoplay.service
install -m 0644 "${SRC}/pocobox-llama.service" /etc/systemd/system/pocobox-llama.service
install -m 0644 "${SRC}/pocobox-voice.service" /etc/systemd/system/pocobox-voice.service
install -m 0644 "${SRC}/pocobox-backlight.service" /etc/systemd/system/pocobox-backlight.service
install -m 0644 "${SRC}/pocobox-autorotate.service" /etc/systemd/system/pocobox-autorotate.service
install -m 0644 "${SRC}/99-pocobox-kiosk.conf" /etc/systemd/system/greetd.service.d/override.conf
mkdir -p /etc/udev/rules.d
install -m 0644 "${SRC}/95-pocobox-touchscreen.rules" /etc/udev/rules.d/95-pocobox-touchscreen.rules
udevadm control --reload-rules
udevadm trigger --subsystem-match=input --action=change 2>/dev/null || true

install -m 0644 "${SRC}/99-pocobox-no-powersave.conf" /etc/NetworkManager/conf.d/99-pocobox-no-powersave.conf
install -m 0644 "${SRC}/99-pocobox-nosuspend.conf" /etc/systemd/sleep.conf.d/99-pocobox-nosuspend.conf
install -m 0644 "${SRC}/55_pocobox.nft" /etc/nftables.d/55_pocobox.nft
if ! cmp -s "${SRC}/99-pocobox-journald.conf" /etc/systemd/journald.conf.d/99-pocobox-journald.conf 2>/dev/null; then
  install -m 0644 "${SRC}/99-pocobox-journald.conf" /etc/systemd/journald.conf.d/99-pocobox-journald.conf
  systemctl restart systemd-journald 2>/dev/null || true
fi
journalctl --vacuum-size=200M >/dev/null 2>&1 || true
install -m 0644 -o user -g user "${SRC}/pocobox-voice.desktop" /home/user/.local/share/applications/pocobox-voice.desktop

addgroup user input 2>/dev/null || true
addgroup user video 2>/dev/null || true
chown -R user:user /srv/pocobox/bin /srv/pocobox/logs /srv/pocobox/stt /home/user/.local/share/applications

if [ -d /srv/pocobox/models/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17 ] && command -v docker >/dev/null 2>&1; then
  if ! (cd /srv/pocobox/stt && docker compose up -d --build); then
    # A failed build must not silently leave the previous container running with
    # stale compose env (observed 2026-12-03: the running STT container kept the
    # old TTS model env after a deploy because its build step failed). Recreate
    # with the already-present image so env changes still take effect.
    echo WARN_pocobox_stt_build_failed_recreating_with_existing_image
    (cd /srv/pocobox/stt && docker compose up -d) || echo WARN_pocobox_stt_start_skipped
  fi
fi

if [ ! -f /usr/local/lib/libpocobox_aec3.so ] || [ /srv/pocobox/bin/pocobox_aec3.cpp -nt /usr/local/lib/libpocobox_aec3.so ]; then
  /srv/pocobox/bin/build-aec3.sh || echo WARN_libpocobox_aec3_build_skipped
fi
if [ ! -f /usr/local/lib/libpocobox_cage_touch.so ] || [ /srv/pocobox/bin/pocobox_cage_touch.c -nt /usr/local/lib/libpocobox_cage_touch.so ]; then
  /srv/pocobox/bin/build-cage-touch.sh || echo WARN_libpocobox_cage_touch_build_skipped
fi
if [ -x /usr/local/bin/squeezelite ] && ! /usr/local/bin/squeezelite -? 2>&1 | grep -qi visexport; then
  /srv/pocobox/bin/build-squeezelite.sh || echo WARN_squeezelite_VISEXPORT_rebuild_skipped
fi

if [ -f /srv/pocobox/models/qwen2.5-0.5b-instruct-q4_k_m.gguf ] && command -v llama-server >/dev/null 2>&1; then
  systemctl daemon-reload
  systemctl enable --now pocobox-llama.service || echo WARN_pocobox_llama_start_skipped
fi

# TIDAL plugin integrity guard: after a power loss during an LMS plugin update
# (observed 2026-12-06) every TIDAL .pm file was 0 bytes and all TIDAL JSON-RPC
# commands closed the connection without a response, so voice/TIDAL playback was
# dead while LMS itself looked healthy. Restore the pinned official release and
# keep the user's plugin prefs (which live in /config/prefs, not this directory).
TIDAL_PLUGIN_DIR=/srv/pocobox/lms/config/cache/InstalledPlugins/Plugins/TIDAL
TIDAL_PLUGIN_VERSION=1.11.1
TIDAL_PLUGIN_SHA256=55d4f7d01cc1e3e7abde536db4c9fa147f518e5febdd1193d21a0c9aa5d2126d
TIDAL_PLUGIN_CURRENT_VERSION="$(sed -n 's:.*<version>\(.*\)</version>.*:\1:p' "${TIDAL_PLUGIN_DIR}/install.xml" 2>/dev/null | head -1)"
if [ -d "${TIDAL_PLUGIN_DIR}" ] && { [ "${TIDAL_PLUGIN_CURRENT_VERSION}" != "${TIDAL_PLUGIN_VERSION}" ] || [ ! -s "${TIDAL_PLUGIN_DIR}/Plugin.pm" ] || find "${TIDAL_PLUGIN_DIR}" -name '*.pm' -size 0 | grep -q .; }; then
  echo "==> Repairing/upgrading TIDAL plugin files (pinned ${TIDAL_PLUGIN_VERSION})"
  TIDAL_TMP="$(mktemp -d)"
  if curl -fsSL --connect-timeout 10 --max-time 120 \
      "https://github.com/michaelherger/lms-plugin-tidal/releases/download/${TIDAL_PLUGIN_VERSION}/TIDAL.zip" \
      -o "${TIDAL_TMP}/TIDAL.zip" \
      && echo "${TIDAL_PLUGIN_SHA256}  ${TIDAL_TMP}/TIDAL.zip" | sha256sum -c - >/dev/null; then
    unzip -q "${TIDAL_TMP}/TIDAL.zip" -d "${TIDAL_TMP}/extract"
    rm -rf "${TIDAL_PLUGIN_DIR}.broken"
    mv "${TIDAL_PLUGIN_DIR}" "${TIDAL_PLUGIN_DIR}.broken"
    mkdir -p "${TIDAL_PLUGIN_DIR}"
    cp -R "${TIDAL_TMP}/extract/." "${TIDAL_PLUGIN_DIR}/"
    if command -v docker >/dev/null 2>&1 && docker inspect pocobox-lms >/dev/null 2>&1; then
      docker exec pocobox-lms chown -R squeezeboxserver:users /config/cache/InstalledPlugins/Plugins/TIDAL || true
      docker restart pocobox-lms >/dev/null || true
    fi
    echo "==> TIDAL plugin restored to ${TIDAL_PLUGIN_VERSION}"
  else
    echo "WARN_tidal_plugin_repair_download_failed (keeping existing files)"
  fi
  rm -rf "${TIDAL_TMP}"
fi

# Apply LMS image/config changes; compose leaves the running container untouched
# when the pinned image and settings are already current.
if command -v docker >/dev/null 2>&1; then
  (cd /srv/pocobox/lms && docker compose up -d)
  # The LMS image has no Python interpreter; use its standalone ARM64 yt-dlp
  # binary so direct YouTube links can play without an iframe.
  python3 - <<'PY'
import json
import time
import urllib.request

payload = json.dumps({
    "id": 1,
    "method": "slim.request",
    "params": ["", ["pref", "plugin.youtube:yt_dlp", "yt-dlp_linux_aarch64"]],
}).encode("utf-8")
for _ in range(20):
    try:
        request = urllib.request.Request(
            "http://127.0.0.1:9000/jsonrpc.js",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=2.0) as response:
            response.read()
        break
    except Exception:
        time.sleep(1.0)
PY
fi

rm -rf "${SRC}"

if ! command -v wlr-randr >/dev/null 2>&1 && command -v apk >/dev/null 2>&1; then
  apk add --no-cache wlr-randr || true
fi

systemctl disable --now pocobox-daily-quiz.timer pocobox-daily-quiz.service 2>/dev/null || true
rm -f /etc/systemd/system/pocobox-daily-quiz.timer /etc/systemd/system/pocobox-daily-quiz.service
systemctl daemon-reload
systemctl reset-failed pocobox-daily-quiz.timer pocobox-daily-quiz.service 2>/dev/null || true
/srv/pocobox/bin/setup-tailscale.sh
systemctl restart nftables 2>/dev/null || nft -f /etc/nftables.d/55_pocobox.nft 2>/dev/null || true
systemctl reload NetworkManager 2>/dev/null || true
systemctl enable --now pocobox-pulseaudio.service pocobox-squeezelite.service pocobox-dac-autoplay.service pocobox-voice.service pocobox-backlight.service pocobox-autorotate.service
systemctl restart pocobox-dac-autoplay.service pocobox-voice.service greetd.service pocobox-backlight.service pocobox-autorotate.service
REMOTE_SCRIPT_EOF

# Inject the actual UI_VERSION (git commit count) into the remote script
sed -i '' "s/UI_VERSION_PLACEHOLDER/UI_VERSION=${UI_VERSION}/" "${REMOTE_SCRIPT}"

scp "${REMOTE_SCRIPT}" "${HOST}:/tmp/pocobox-deploy/remote_setup.sh"

SSH_TTY_OPT=""
[ -t 0 ] && SSH_TTY_OPT="-tt"
ssh ${SSH_TTY_OPT} "${HOST}" 'sudo sh /tmp/pocobox-deploy/remote_setup.sh'

rm -f "${REMOTE_SCRIPT}"

echo "==> Deploy complete!"
