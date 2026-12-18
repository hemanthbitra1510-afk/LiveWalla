#!/bin/bash
# =====================================================================
#  NorisVue - install the stream server (MediaMTX) on a server.
#
#  Site PCs push camera video here (RTMP 1935 / RTSP 8554) and the
#  NorisVue app plays it over HTTPS on port 8888. Without it, live
#  view and playback fail with net::ERR on index.m3u8.
#
#  Needs root, so it cannot run on shared hosting. Works on:
#   - a plain Ubuntu/Debian VPS: gets a free Let's Encrypt certificate
#     with certbot (works next to an existing nginx website)
#   - a cPanel server with root: uses cPanel's AutoSSL certificate
#     through fix_stream_cert.sh
#
#  1. The stream name must point at this server (DNS A record).
#     If the server already has a certificate for that name, it is used.
#  2. Put install_mediamtx.sh and mediamtx.yml in one folder
#     (on cPanel also fix_stream_cert.sh).
#  3. As root:   bash install_mediamtx.sh norisremote.com
#     (no name given = stream.norisvue.com)
#
#  Safe to run again: an installed MediaMTX and an existing
#  certificate are kept; an existing config is backed up.
# =====================================================================
set -u
DOMAIN=${1:-stream.norisvue.com}
DIR=$(dirname "$(readlink -f "$0")")
BIN=/usr/local/bin/mediamtx
CFG=/usr/local/etc/mediamtx.yml
PORTS="1935 8554 8888"

[ "$(id -u)" = 0 ] || { echo "!! Run this as root (sudo -i first)."; exit 1; }
[ -f "$DIR/mediamtx.yml" ] || { echo "!! Put mediamtx.yml in $DIR next to this script."; exit 1; }

# Files uploaded from Windows can have CRLF line endings; bash and YAML need LF.
sed -i 's/\r$//' "$DIR/mediamtx.yml" "$DIR/fix_stream_cert.sh" 2>/dev/null

# --- 1. The ports must not be used by another program ------------------
for p in $PORTS; do
  owner=$(ss -ltnpH "sport = :$p" 2>/dev/null | grep -o 'users:(("[^"]*' | head -1 | cut -d'"' -f2)
  if [ -n "$owner" ] && [ "$owner" != mediamtx ]; then
    echo "!! Port $p is already used by '$owner'. Nothing was changed."
    exit 1
  fi
done

# --- 2. The MediaMTX program ------------------------------------------
if [ -x "$BIN" ]; then
  echo "MediaMTX already installed: $("$BIN" --version 2>/dev/null)"
else
  case "$(uname -m)" in
    x86_64)  ARCHES="amd64" ;;
    aarch64) ARCHES="arm64 arm64v8" ;;
    *) echo "!! Unsupported CPU: $(uname -m)"; exit 1 ;;
  esac
  TAG=$(curl -fsSL -o /dev/null -w '%{url_effective}' \
          https://github.com/bluenviron/mediamtx/releases/latest | sed 's#.*/tag/##')
  [ -n "$TAG" ] || { echo "!! Could not reach github.com to download MediaMTX."; exit 1; }
  TMP=$(mktemp -d)
  for A in $ARCHES; do
    curl -fsSL -o "$TMP/m.tgz" \
      "https://github.com/bluenviron/mediamtx/releases/download/$TAG/mediamtx_${TAG}_linux_${A}.tar.gz" && break
  done
  tar -xzf "$TMP/m.tgz" -C "$TMP" mediamtx 2>/dev/null \
    || { echo "!! Downloading MediaMTX $TAG failed."; rm -rf "$TMP"; exit 1; }
  install -m 755 "$TMP/mediamtx" "$BIN"
  rm -rf "$TMP"
  echo "Installed MediaMTX $TAG"
fi

# --- 3. Config (old one kept as mediamtx.yml.bak.<time>) ---------------
mkdir -p "$(dirname "$CFG")"
if [ -f "$CFG" ]; then
  cp "$CFG" "$CFG.bak.$(date +%Y%m%d%H%M%S)"
  echo "Existing config backed up next to $CFG"
fi
install -m 644 "$DIR/mediamtx.yml" "$CFG"

# --- 4. Open the ports in the server firewall -------------------------
if [ -f /etc/csf/csf.conf ]; then
  for p in $PORTS; do
    grep -qE "^TCP_IN *= *\"(.*,)?$p(,.*)?\"" /etc/csf/csf.conf \
      || sed -i -E "s/^(TCP_IN *= *\"[^\"]*)\"/\1,$p\"/" /etc/csf/csf.conf
  done
  csf -r >/dev/null 2>&1 && echo "Opened ports $PORTS in CSF."
elif command -v ufw >/dev/null && ufw status 2>/dev/null | grep -q "Status: active"; then
  for p in $PORTS 80; do ufw allow "$p/tcp" >/dev/null; done
  echo "Opened ports $PORTS 80 in ufw."
elif systemctl is-active --quiet firewalld; then
  for p in $PORTS 80; do firewall-cmd --permanent --add-port="$p/tcp" >/dev/null; done
  firewall-cmd --reload >/dev/null && echo "Opened ports $PORTS 80 in firewalld."
else
  echo "No server firewall found (ports $PORTS are not blocked here)."
fi

# --- 5. HTTPS certificate (plain VPS: Let's Encrypt) -------------------
if [ ! -d /var/cpanel ]; then
  # Reuse a certificate this server already has for $DOMAIN, whatever its
  # folder is called (certbot names it after the first domain it was made for).
  LIVE=""
  for d in /etc/letsencrypt/live/*/; do
    [ -f "$d/fullchain.pem" ] || continue
    openssl x509 -noout -checkend 0 -in "$d/fullchain.pem" >/dev/null 2>&1 || continue
    openssl x509 -noout -ext subjectAltName -in "$d/fullchain.pem" 2>/dev/null \
      | grep -qE "DNS:$DOMAIN(,|\$)" && { LIVE=${d%/}; break; }
  done
  if [ -n "$LIVE" ]; then
    echo "Using the existing certificate for $DOMAIN in $LIVE"
  else
    LIVE=/etc/letsencrypt/live/$DOMAIN
    IP=$(getent ahostsv4 "$DOMAIN" | awk 'NR==1{print $1}')
    [ -n "$IP" ] || { echo "!! $DOMAIN does not resolve yet. Set its A record first."; exit 1; }
    echo "$DOMAIN points to $IP (must be this server)."

    if ! command -v certbot >/dev/null; then
      command -v apt-get >/dev/null || { echo "!! Install certbot, then run this again."; exit 1; }
      apt-get update -qq && apt-get install -y -qq certbot >/dev/null \
        || { echo "!! Could not install certbot."; exit 1; }
    fi

    if systemctl is-active --quiet nginx; then
      # nginx already owns port 80: answer Let's Encrypt's check through it,
      # in its own small server block that touches no existing site.
      mkdir -p /var/www/letsencrypt
      cat > "/etc/nginx/conf.d/$DOMAIN-acme.conf" <<EOF
server {
    listen 80;
    server_name $DOMAIN;
    location /.well-known/acme-challenge/ { root /var/www/letsencrypt; }
    location / { return 404; }
}
EOF
      if ! nginx -t >/dev/null 2>&1; then
        rm -f "/etc/nginx/conf.d/$DOMAIN-acme.conf"
        echo "!! nginx rejected the extra server block; nothing was changed in nginx."
        exit 1
      fi
      systemctl reload nginx
      AUTH="--webroot -w /var/www/letsencrypt"
    elif [ -z "$(ss -ltnH 'sport = :80' 2>/dev/null)" ]; then
      AUTH="--standalone"
    else
      echo "!! Port 80 is used by a program other than nginx."
      echo "   Get a certificate for $DOMAIN another way, then run this again."
      exit 1
    fi

    certbot certonly $AUTH -d "$DOMAIN" --non-interactive --agree-tos \
            --register-unsafely-without-email \
      || { echo "!! certbot failed. Check that $DOMAIN points to this server"
           echo "   and that port 80 is open in your VPS provider's firewall."; exit 1; }
  fi
  sed -i -E '/^#?[[:space:]]*hls(Encryption|ServerKey|ServerCert):/d' "$CFG"
  printf '\nhlsEncryption: yes\nhlsServerKey: %s/privkey.pem\nhlsServerCert: %s/fullchain.pem\n' \
         "$LIVE" "$LIVE" >> "$CFG"
  # certbot renews certificates by itself; restart MediaMTX after a renewal
  # so it serves the new one.
  mkdir -p /etc/letsencrypt/renewal-hooks/deploy
  printf '#!/bin/sh\nsystemctl restart mediamtx\n' > /etc/letsencrypt/renewal-hooks/deploy/restart-mediamtx.sh
  chmod 755 /etc/letsencrypt/renewal-hooks/deploy/restart-mediamtx.sh
fi

# --- 6. Run it as a service that also starts after a reboot -----------
cat > /etc/systemd/system/mediamtx.service <<EOF
[Unit]
Description=MediaMTX stream server (NorisVue)
Wants=network-online.target
After=network-online.target

[Service]
ExecStart=$BIN $CFG
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable mediamtx >/dev/null 2>&1
systemctl restart mediamtx
sleep 3
if ! systemctl is-active --quiet mediamtx; then
  echo "!! MediaMTX did not start. Last log lines:"
  journalctl -u mediamtx -n 20 --no-pager
  exit 1
fi
echo "MediaMTX is running."

# --- 7. HTTPS certificate (cPanel: AutoSSL) ----------------------------
if [ -d /var/cpanel ]; then
  if [ ! -f "$DIR/fix_stream_cert.sh" ]; then
    echo "!! fix_stream_cert.sh is not in $DIR. Upload it, then run:"
    echo "     bash $DIR/fix_stream_cert.sh"
    exit 1
  fi
  if ! bash "$DIR/fix_stream_cert.sh"; then
    echo
    echo "!! MediaMTX runs, but port 8888 has no valid HTTPS certificate yet."
    echo "   In cPanel > SSL/TLS Status, tick $DOMAIN and click 'Run AutoSSL'."
    echo "   Once it shows a valid certificate, run:"
    echo "     bash $DIR/fix_stream_cert.sh"
    exit 1
  fi
fi

# --- 8. Check HTTPS on 8888 with full certificate verification ---------
sleep 2
CODE=$(curl -s -o /dev/null -w '%{http_code}' -m 10 \
         --resolve "$DOMAIN:8888:127.0.0.1" "https://$DOMAIN:8888/check/index.m3u8")
echo
if [ "$CODE" != "000" ]; then
  echo "OK: https://$DOMAIN:8888 answers with a valid certificate."
else
  echo "!! https://$DOMAIN:8888 did not answer with a valid certificate."
  journalctl -u mediamtx -n 10 --no-pager
  exit 1
fi
echo "Listening ports:"
ss -ltn | grep -E ':(1935|8554|8888) '
echo
echo "Done. If your VPS provider has its own firewall (security group),"
echo "allow TCP $PORTS there too. Then start NorisVue on the site PC; this"
echo "should play:  https://$DOMAIN:8888/<stream_name>/index.m3u8"
