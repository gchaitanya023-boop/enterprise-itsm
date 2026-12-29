#!/bin/sh
# Opens the pages on the address of the server, encrypted, each with a login.
#
#   sudo sh public.sh        open them
#   sudo sh public.sh off    close them again
#
# It changes nothing in the AWS firewall. Until you allow a port there, nobody gets in.
set -eu

name=lab-gateway
image=caddy:2-alpine
folder=/opt/gateway

docker rm -f "$name" >/dev/null 2>&1 || true
if [ "${1:-}" = off ]; then
    echo "Closed. Delete the rules in the AWS firewall too"
    exit 0
fi

public=$(curl -fsS https://checkip.amazonaws.com)
private=$(ip -4 route get 1.1.1.1 | sed -n 's/.* src \([0-9.]*\).*/\1/p')

umask 077
mkdir -p "$folder"
[ -f "$folder/password" ] || openssl rand -hex 12 >"$folder/password"
hash=$(docker run --rm -i "$image" caddy hash-password <"$folder/password")

# The programs listen on 127.0.0.1 only. This listens on the other address, with the
# same port numbers, and passes on what is allowed.
cat >"$folder/Caddyfile" <<CADDY
{
	admin off
	auto_https disable_redirects
	skip_install_trust
	default_sni $public
}

(open) {
	bind $private
	tls internal
}

# The agents have no login of their own, so they get one here.
https://$public:8200 {
	import open
	basic_auth {
		admin $hash
	}
	reverse_proxy 127.0.0.1:8200 {
		header_up Host localhost
		header_up -Authorization
	}
}

# These three ask for a login themselves.
https://$public:3000 {
	import open
	reverse_proxy 127.0.0.1:3000
}

https://$public:8090 {
	import open
	reverse_proxy 127.0.0.1:8090
}

https://$public:9000 {
	import open
	reverse_proxy 127.0.0.1:9000
}
CADDY

docker run --detach --name "$name" --network host --restart unless-stopped \
    --volume "$folder/Caddyfile:/etc/caddy/Caddyfile:ro" --volume lab-gateway:/data \
    "$image" >/dev/null

ask() { # the answer of one page: 200 is open, 401 asks for a login, 000 is nothing
    curl -ks -o /dev/null -w '%{http_code}' --max-time 10 \
        --connect-to "$public:$1:$private:$1" "https://$public:$1/" || true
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

cat <<END

OPEN, as soon as the AWS firewall allows it:

  Sample app        https://$public:3000   answers $(ask 3000)
  Security agents   https://$public:8200   answers 401, so it asks for a login
  Jenkins           https://$public:8090   answers $(ask 8090)
  SonarQube         https://$public:9000   answers $(ask 9000)

  Login for the agents: admin, and the password from: sudo cat $folder/password
END
