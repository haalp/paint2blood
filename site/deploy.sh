#!/bin/sh
# Publishes https://paint2blood.dev. Needs node, and CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID in the environment.
set -eu
cd "$(dirname "$0")"
# The film is too large for the repository.
[ -f public/films/paint2blood.mp4 ] || curl -fsSL -o public/films/paint2blood.mp4 https://haalp.dev/films/paint2blood.mp4
exec npx --yes wrangler@4 deploy
