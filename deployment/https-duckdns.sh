#!/usr/bin/env bash
# Trusted HTTPS for the app: a DuckDNS name pointing at the server's Tailscale IP, and a Let's Encrypt
# certificate obtained with a DNS-01 challenge (acme.sh + DuckDNS TXT records), so no port is opened to
# the internet. Run on oci-server as root; safe to re-run.
#
#   sudo install -m 600 /dev/null /root/duckdns.token && sudo nano /root/duckdns.token   # paste the token
#   sudo bash deployment/https-duckdns.sh <subdomain>          # e.g. fran-english -> fran-english.duckdns.org
#
# What it changes: the DuckDNS A record; acme.sh in /root/.acme.sh; a daily systemd timer (acme-renew);
# /etc/ssl/duckdns/<name>/; a NEW nginx site /etc/nginx/sites-available/english-assistant (the existing
# "openclaw" site is not touched). nginx is reloaded only if `nginx -t` passes.
set -euo pipefail

SUB="${1:?usage: $0 <duckdns subdomain, without .duckdns.org>}"
DOMAIN="$SUB.duckdns.org"
TOKEN_FILE=/root/duckdns.token
ACME_VERSION=3.1.1   # pinned release of acmesh-official/acme.sh
ACME_HOME=/root/.acme.sh
CERT_DIR="/etc/ssl/duckdns/$DOMAIN"
SITE=/etc/nginx/sites-available/english-assistant

[[ $EUID -eq 0 ]] || { echo "Run as root (sudo)." >&2; exit 1; }
[[ -s $TOKEN_FILE ]] || { echo "Put the DuckDNS token in $TOKEN_FILE (mode 600) first." >&2; exit 1; }
chmod 600 "$TOKEN_FILE"
TOKEN="$(tr -d '[:space:]' < "$TOKEN_FILE")"
TS_IP="$(tailscale ip -4 | head -1)"

echo "1/5 DuckDNS: $DOMAIN -> $TS_IP (Tailscale address: reachable only inside the tailnet)"
reply="$(curl -fsS "https://www.duckdns.org/update?domains=$SUB&token=$TOKEN&ip=$TS_IP")"
[[ $reply == OK ]] || { echo "DuckDNS refused the update (wrong subdomain or token?)" >&2; exit 1; }

echo "2/5 acme.sh $ACME_VERSION"
if [[ ! -x $ACME_HOME/acme.sh ]]; then
  tmp="$(mktemp -d)"
  git -c advice.detachedHead=false clone -q --depth 1 --branch "$ACME_VERSION" \
    https://github.com/acmesh-official/acme.sh.git "$tmp/acme.sh"
  # --nocron: the server has no cron; renewal runs from a systemd timer (step 5).
  (cd "$tmp/acme.sh" && ./acme.sh --install --home "$ACME_HOME" --no-profile --nocron --force)
  rm -rf "$tmp"
fi
acme() { "$ACME_HOME/acme.sh" --home "$ACME_HOME" "$@"; }

echo "3/5 Certificate for $DOMAIN (DNS-01 via DuckDNS; the TXT record can take a minute)"
export DuckDNS_Token="$TOKEN"
if ! acme --list | grep -q "^$DOMAIN "; then
  acme --issue --server letsencrypt --dns dns_duckdns --dnssleep 60 -d "$DOMAIN" --keylength ec-256
fi
mkdir -p "$CERT_DIR" && chmod 700 "$CERT_DIR"
acme --install-cert -d "$DOMAIN" --ecc \
  --key-file "$CERT_DIR/key.pem" --fullchain-file "$CERT_DIR/fullchain.pem" \
  --reloadcmd "nginx -t && systemctl reload nginx"

echo "4/5 nginx site $SITE"
cat > "$SITE" <<EOF
# English Assistant on its DuckDNS name, with a Let's Encrypt certificate (deployment/https-duckdns.sh).
server {
    listen 443 ssl;  # same options as the existing site on this port (nginx warns if they differ)
    server_name $DOMAIN;

    ssl_certificate $CERT_DIR/fullchain.pem;
    ssl_certificate_key $CERT_DIR/key.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    add_header Strict-Transport-Security "max-age=31536000" always;

    location = / {
        return 302 /assistant/;
    }

    location /assistant/ {
        proxy_pass http://127.0.0.1:8090;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto https;
        proxy_buffering off;
        proxy_read_timeout 600s;
        client_max_body_size 1m;
    }

    location / {
        return 404;
    }
}

server {
    listen 80;
    server_name $DOMAIN;
    return 301 https://\$host\$request_uri;
}
EOF
ln -sf "$SITE" /etc/nginx/sites-enabled/english-assistant

echo "5/5 renewal timer, nginx -t and reload"
cat > /etc/systemd/system/acme-renew.service <<UNIT
[Unit]
Description=Renew Let's Encrypt certificates (acme.sh)
After=network-online.target

[Service]
Type=oneshot
ExecStart=$ACME_HOME/acme.sh --cron --home $ACME_HOME
UNIT
cat > /etc/systemd/system/acme-renew.timer <<UNIT
[Unit]
Description=Daily acme.sh renewal check

[Timer]
OnCalendar=daily
RandomizedDelaySec=1h
Persistent=true

[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable --now acme-renew.timer
nginx -t
systemctl reload nginx
echo "Done: https://$DOMAIN/assistant/  (renewal timer: $(systemctl is-enabled acme-renew.timer))"
