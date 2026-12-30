#!/bin/sh
# Starts Jenkins on the lab server and begins the first build. lab.sh runs this.
# It works on a copy, so the code of the lab stays as it is.
set -eu
umask 022

code="$(cd "$(dirname "$0")/../.." && pwd)"
folder=/opt/jenkins
site=http://127.0.0.1:8090

if [ "$(awk '/MemTotal/ {print int($2 / 1024)}' /proc/meminfo)" -lt 12000 ]; then
    echo "Jenkins is left out, because this server has too little memory for it"
    exit 0
fi

echo "Starting Jenkins..."
mkdir -p "$folder"
cp "$code"/jenkins/* "$folder/"
# The repository is public, so Jenkins needs no password for GitHub.
sed -i "/credentials('github')/d" "$folder/jenkins.yaml"
# On Linux, only members of one group may use Docker.
group=$(stat -c %g /var/run/docker.sock)
sed -i "s/group_add: .*/group_add: [\"0\", \"$group\"]/" "$folder/docker-compose.yml"
if [ ! -f "$folder/.env" ]; then
    password=$(openssl rand -hex 12)
    (
        umask 077
        printf 'JENKINS_ADMIN_PASSWORD=%s\nGITHUB_TOKEN=not-used\n' "$password" >"$folder/.env"
    )
fi
docker compose -f "$folder/docker-compose.yml" --env-file "$folder/.env" \
    up -d --build --wait --wait-timeout 600
# Jenkins comes back by itself after a stop and start of the server.
docker update --restart unless-stopped \
    "$(docker compose -f "$folder/docker-compose.yml" --env-file "$folder/.env" ps -q jenkins)" >/dev/null

# Jenkins finds its 5-minute trigger in the first build, so start that one here.
# The password goes through a file, so that it is not in the list of programs.
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
password=$(sed -n 's/^JENKINS_ADMIN_PASSWORD=//p' "$folder/.env")
printf 'user = "admin:%s"\ncookie-jar = "%s/jar"\ncookie = "%s/jar"\n' \
    "$password" "$work" "$work" >"$work/curl"
# Some Jenkins servers want an extra code with every change.
curl -fsS -K "$work/curl" "$site/crumbIssuer/api/json" 2>/dev/null |
    python3 -c 'import json, sys
c = json.load(sys.stdin)
print("header = \"%s: %s\"" % (c["crumbRequestField"], c["crumb"]))' \
        >>"$work/curl" 2>/dev/null || true
curl -fsS -K "$work/curl" -X POST "$site/job/enterprise-itsm/build"

echo "Jenkins runs its first build. Tunnel: 8090 to localhost:8090. Name: admin"
echo "Its password: sudo grep JENKINS_ADMIN_PASSWORD $folder/.env"
