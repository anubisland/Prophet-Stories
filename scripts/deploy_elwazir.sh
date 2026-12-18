#!/usr/bin/env bash
# Deploy the static site to https://prophets.elwazir.org (self-hosted Caddy).
set -euo pipefail
cd "$(dirname "$0")/.."

SLUG=prophets
HOST=admin@ssh.elwazir.org
DEST=/mnt/ZFS/elwazir-apps/www/$SLUG/
SSH='ssh -o ProxyCommand="cloudflared access ssh --hostname %h"'

OUT=$(mktemp -d)
chmod 755 "$OUT"
trap 'rm -rf "$OUT"' EXIT

# Plain HTML site: ship only runtime files (no docs, tools, zip, dotfiles).
cp ./*.html manifest.json sw.js icon-192.png icon-512.png "$OUT"/
cp -R audio "$OUT"/
find "$OUT" -name '.*' -exec rm -rf {} +

[ -f "$OUT/index.html" ] || { echo "index.html missing; refusing to deploy" >&2; exit 1; }

eval "$SSH" "$HOST" "mkdir -p '$DEST'"
rsync -az --delete -e "$SSH" "$OUT"/ "$HOST:$DEST"
echo "Deployed to https://$SLUG.elwazir.org/"
