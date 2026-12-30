#!/bin/sh
# Opens the pages on the address of the server. Jenkins, SonarQube and the sample app
# have their own login. The agents have none, so they get one here.
#
#   sudo sh public.sh          open them with http, also after every start of the server.
#                              Passwords are not encrypted: only for a short demo
#   sudo sh public.sh https    the same, but encrypted. The browser shows a warning
#   sudo sh public.sh off      close them again
#
# It changes nothing in the AWS firewall. For that, use: sh tf.sh open
set -eu

name=lab-gateway
image=caddy:2-alpine
folder=/opt/gateway
unit=/etc/systemd/system/lab-gateway.service
here="$(cd "$(dirname "$0")" && pwd)"

docker rm -f "$name" >/dev/null 2>&1 || true
if [ "${1:-}" = off ]; then
    systemctl disable --quiet lab-gateway 2>/dev/null || true
    rm -f "$unit"
    echo "Closed. Now close the AWS firewall too: sh tf.sh close, and sh tf.sh apply"
    exit 0
fi

public=$(curl -fsS --retry 10 --retry-connrefused https://checkip.amazonaws.com)
private=$(ip -4 route get 1.1.1.1 | sed -n 's/.* src \([0-9.]*\).*/\1/p')

if [ "${1:-}" = https ]; then
    kind=https
    site="https://$public"
    tls="tls internal"
else
    kind=http
    site="http://"
    tls=
fi

umask 077
mkdir -p "$folder"
[ -f "$folder/password" ] || openssl rand -hex 12 >"$folder/password"
hash=$(docker run --rm -i "$image" caddy hash-password <"$folder/password")

# The programs listen on 127.0.0.1 only. This listens on the other address, with the
# same port numbers, and passes on what is allowed.
{
    cat <<CADDY
{
	admin off
	auto_https disable_redirects
	skip_install_trust
	default_sni $public
}

$site:8200 {
	bind $private
	$tls
	basic_auth {
		admin $hash
	}
	reverse_proxy 127.0.0.1:8200 {
		header_up Host localhost
		header_up -Authorization
	}
}
CADDY
    for port in 3000 8090 9000; do
        cat <<CADDY

$site:$port {
	bind $private
	$tls
	reverse_proxy 127.0.0.1:$port
}
CADDY
    done
} >"$folder/Caddyfile"

docker run --detach --name "$name" --network host --restart unless-stopped \
    --volume "$folder/Caddyfile:/etc/caddy/Caddyfile:ro" --volume lab-gateway:/data \
    "$image" >/dev/null

ask() { # the answer of one page: 200 is open, 401 asks for a login, 000 is nothing
    curl -ks -o /dev/null -w '%{http_code}' --max-time 10 \
        --connect-to "$public:$1:$private:$1" "$kind://$public:$1/" || true
}

tries=0
until [ "$(ask 8200)" = 401 ]; do
    tries=$((tries + 1))
    if [ "$tries" -gt 15 ]; then
        docker logs --tail 15 "$name" 2>&1 | cut -c1-300
        docker rm -f "$name" >/dev/null
        echo "STOP: the agents page did not ask for a login, so everything is closed"
        exit 1
    fi
    sleep 2
done

# The address changes when the server is stopped and started, so do this again then.
cat >"$unit" <<UNIT
[Unit]
Description=Opens the pages of the lab on the new address
After=docker.service network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/bin/sh $here/public.sh $kind

[Install]
WantedBy=multi-user.target
UNIT
chmod 644 "$unit"
systemctl daemon-reload
systemctl enable --quiet lab-gateway

cat <<END

OPEN, as soon as the AWS firewall allows it:

  Sample app        $kind://$public:3000   answers $(ask 3000)
  Security agents   $kind://$public:8200   answers 401, so it asks for a login
  Jenkins           $kind://$public:8090   answers $(ask 8090)
  SonarQube         $kind://$public:9000   answers $(ask 9000)

  Login for the agents: admin, and the password from: sudo cat $folder/password
END
