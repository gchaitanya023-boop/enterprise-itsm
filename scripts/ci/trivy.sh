#!/bin/sh
# Runs inside the Trivy container. Makes two reports of everything we release:
#   trivy-*.json  known HIGH and CRITICAL security holes that have a fix
#   sbom-*.json   every component inside it (an SBOM, in the CycloneDX format)
# It only collects. The stage "Release gate" decides what stops the build.
set -eu

scan() {
    name="$1"
    shift
    echo "=== $name ==="
    trivy "$@" --quiet --scanners vuln --ignore-unfixed --severity HIGH,CRITICAL \
        --format json --output "/tmp/reports/trivy-$name.json"
    trivy convert --quiet --format table "/tmp/reports/trivy-$name.json"
    trivy "$@" --quiet --format cyclonedx --output "/tmp/reports/sbom-$name.json"
}

scan libraries fs /src/libraries
scan backend-image image --input /src/backend.tar
scan frontend-image image --input /src/frontend.tar

# The list of known holes changes every day, so keep the date of the one used.
trivy version --format json > /tmp/reports/database-trivy.json
