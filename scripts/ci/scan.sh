#!/bin/sh
# Runs one security scanner in its own container, on a copy of the files.
# The scanner cannot reach Docker, Jenkins or any secret, even if it is hacked.
#
# Usage: scan.sh <name> <folder to scan> [docker options] -- <image> [arguments]
# The scanner finds the files in /src and writes its reports to /tmp/reports.
set -eu

container="itsm-ci-scan-$1"
source="$2"
shift 2

options=""
while [ "$1" != "--" ]; do
    options="$options $1"
    shift
done
shift

docker rm -f "$container" >/dev/null 2>&1 || true
# shellcheck disable=SC2086  # the options are separate words on purpose
docker create --name "$container" $options "$@" >/dev/null

empty=$(mktemp -d)
docker cp "$source/." "$container:/src" >/dev/null
docker cp "$empty/." "$container:/tmp/reports" >/dev/null
rmdir "$empty"

result=0
docker start --attach "$container" || result=$?

mkdir -p reports
docker cp "$container:/tmp/reports/." reports/ >/dev/null || true
docker rm -f "$container" >/dev/null
exit "$result"
