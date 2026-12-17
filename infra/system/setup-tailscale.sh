#!/bin/sh
set -u

# Tailscale is optional infrastructure: connectivity or login problems must not
# interrupt deployment of the core PocoBox services.
if ! command -v tailscale >/dev/null 2>&1; then
  if ! apk add --no-cache tailscale; then
    echo "WARN_tailscale_install_failed"
    exit 0
  fi
fi

if ! systemctl enable --now tailscaled.service; then
  echo "WARN_tailscaled_enable_failed"
  exit 0
fi

state="$(tailscale status --json 2>/dev/null | python3 -c 'import json, sys; print(json.load(sys.stdin).get("BackendState", ""))' 2>/dev/null || true)"
if [ "${state}" = "Running" ]; then
  echo "==> Tailscale is already connected; preserving the existing configuration"
  exit 0
fi

echo "==> Tailscale needs login. Authenticate in your browser at the URL below."
echo "    Deployment will continue if login is not completed now."
if tailscale up --hostname=pocobox --timeout=5s; then
  echo "==> Tailscale connected"
else
  echo "WARN_tailscale_login_pending (run: sudo tailscale up --hostname=pocobox)"
fi

exit 0
