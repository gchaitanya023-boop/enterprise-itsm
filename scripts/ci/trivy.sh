#!/bin/sh
# Runs inside the Trivy container. Looks for known security holes that have a fix.
# HIGH and CRITICAL ones are reported. Only CRITICAL ones fail the build.
set -u
failed=0

scan() {
    name="$1"
    shift
    echo "=== $name ==="
    trivy "$@" --quiet --scanners vuln --ignore-unfixed --severity HIGH,CRITICAL \
        --format json --output "/tmp/reports/trivy-$name.json" || exit 2
    trivy convert --quiet --format table "/tmp/reports/trivy-$name.json"
    trivy "$@" --quiet --scanners vuln --ignore-unfixed --severity CRITICAL \
        --exit-code 1 --format json --output /dev/null || failed=1
}

scan libraries fs /src/libraries
scan backend-image image --input /src/backend.tar
scan frontend-image image --input /src/frontend.tar

if [ "$failed" = 1 ]; then
    echo "A CRITICAL security hole has a fix. Update the package named above."
fi
exit "$failed"
