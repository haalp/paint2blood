#!/bin/sh
# Publishes https://paint2blood.dev. Needs node, and CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID in the environment.
set -eu
cd "$(dirname "$0")"
# The films are too large for the repository.
get() { [ -f "public/films/$1" ] || curl -fsSL -o "public/films/$1" "$2"; }
get paint2blood.mp4 https://haalp.dev/films/paint2blood.mp4
for f in ep2.mp4 python-coverage.mp4; do get $f https://github.com/haalp/paint2blood/releases/download/v0.4.0/$f; done
# The chess engine is built from bench/sunfish; its README says how. This is the file of the release.
engine=public/chess/sunfish.wasm
[ -f $engine ] || curl -fsSL -o $engine https://github.com/haalp/paint2blood/releases/download/v0.5.0/sunfish.wasm
echo "480c35de1bb33dca1bd89e64ee0ed3bc2f1f0baa846e9fa51f6c2e831757c72e  $engine" | shasum -a 256 -c - >/dev/null
exec npx --yes wrangler@4 deploy
