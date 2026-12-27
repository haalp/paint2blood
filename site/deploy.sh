#!/bin/sh
# Publishes https://paint2blood.dev. Needs node, and CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID in the environment.
set -eu
cd "$(dirname "$0")"
# The films are too large for the repository.
get() { [ -f "public/films/$1" ] || curl -fsSL -o "public/films/$1" "$2"; }
get paint2blood.mp4 https://haalp.dev/films/paint2blood.mp4
for f in ep2.mp4 python-coverage.mp4; do get $f https://github.com/haalp/paint2blood/releases/download/v0.3.0/$f; done
exec npx --yes wrangler@4 deploy
