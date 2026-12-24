#!/bin/sh
# Fetch es-toolkit at the commit the port was written against, then check the port.
# usage: ./run.sh [check|bench] [options]
set -eu
here=$(cd "$(dirname "$0")" && pwd)
commit=e37c4e76296699ac43204c732acedf4cd23ad1ba
if [ ! -d "$here/original/.git" ]; then
  git init -q "$here/original"
  git -C "$here/original" remote add origin https://github.com/toss/es-toolkit
fi
git -C "$here/original" fetch -q --depth 1 origin "$commit"
git -C "$here/original" checkout -q "$commit"
command=${1:-check}
[ $# -eq 0 ] || shift
exec "$here/../../paint2blood" "$command" "$here/port" --all "$@"
