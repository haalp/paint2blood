#!/bin/sh
# Starts a program that reads its input from a file. usage: run.sh INPUT LIMITS PROGRAM [ARGUMENT...]
# LIMITS is "none", "files" (the program can't fill the disk) or "memory" (and can't take more than 4 GB).
# The program and its arguments are never read as shell text.
input=$1
limits=$2
shift 2
if [ "$limits" != none ]; then ulimit -f 200000 2>/dev/null; fi
if [ "$limits" = memory ]; then ulimit -v 4000000 2>/dev/null; fi
exec "$@" <"$input"
