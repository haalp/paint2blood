#!/bin/sh
# Installs the latest release of paint2blood, or updates it:
#   curl -fsSLO https://raw.githubusercontent.com/haalp/paint2blood/main/install.sh && sh install.sh
# PAINT2BLOOD_VERSION picks a release, such as v0.1.0. PAINT2BLOOD_DIR and PAINT2BLOOD_BIN pick the folders.
# To remove it, delete the two paths it prints and ~/.cache/paint2blood.
set -eu

fail() {
  echo "paint2blood: $1" >&2
  exit 1
}

# Everything is in a function, so that a download that was cut off runs nothing.
main() {
  repo=https://github.com/haalp/paint2blood
  dir=${PAINT2BLOOD_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/paint2blood}
  bin=${PAINT2BLOOD_BIN:-$HOME/.local/bin}
  command -v curl >/dev/null || fail "curl is needed"

  version=${PAINT2BLOOD_VERSION:-}
  if [ -z "$version" ]; then
    version=$(curl -fsS -o /dev/null -w '%{redirect_url}' "$repo/releases/latest") || fail "can't reach $repo"
    version=${version##*/}
  fi
  case $version in v[0-9]*) ;; *) fail "no release found, got '$version'" ;; esac

  # Only a folder of an earlier install is replaced, and only a link in bin.
  if [ -e "$dir" ] && [ ! -f "$dir/.installed" ]; then fail "$dir exists and isn't an install of paint2blood"; fi
  if [ -e "$bin/paint2blood" ] && [ ! -L "$bin/paint2blood" ]; then fail "$bin/paint2blood exists and isn't a link"; fi

  mkdir -p "$(dirname "$dir")" "$bin"
  work=$(mktemp -d "$dir.XXXXXX")
  trap 'rm -rf "$work"' EXIT
  curl -fsSL -o "$work/source.tar.gz" "$repo/archive/refs/tags/$version.tar.gz" || fail "can't download $version"
  mkdir "$work/new"
  tar -xzf "$work/source.tar.gz" -C "$work/new" --strip-components 1
  [ -x "$work/new/paint2blood" ] || fail "the download has no paint2blood in it"
  echo "$version" > "$work/new/.installed"
  if [ -e "$dir" ]; then mv "$dir" "$work/old"; fi
  mv "$work/new" "$dir"
  ln -sf "$dir/paint2blood" "$bin/paint2blood"

  echo "Installed paint2blood $version in $dir, with a link in $bin/paint2blood"
  if ! command -v "${BLOOD:-blood}" >/dev/null; then
    echo "It needs Blood, which isn't on your PATH: https://github.com/anomalyco/blood"
  fi
  case ":$PATH:" in
    *":$bin:"*) echo "Try it: paint2blood scan YOUR_PROJECT" ;;
    *) echo "Add $bin to your PATH, then try: paint2blood scan YOUR_PROJECT" ;;
  esac
}

main "$@"
