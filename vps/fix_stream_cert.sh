#!/bin/bash
# =====================================================================
#  NorisVue - give the stream server (MediaMTX, port 8888) a valid
#  HTTPS certificate, and keep it valid from now on.
#
#  Why: MediaMTX was still serving the certificate that expired on
#  5 Oct 2026, so browsers on other devices refused the live video.
#
#  How: cPanel (AutoSSL) already renews a certificate for
#  stream.norisvue.com automatically. This makes MediaMTX use
#  that same certificate, and checks every night for a renewed one.
#
#  Run once on the server as root:   bash fix_stream_cert.sh
# =====================================================================
DOMAIN=stream.norisvue.com

CFG=$(ls /opt/mediamtx/mediamtx.yml /usr/local/etc/mediamtx.yml \
         /etc/mediamtx/mediamtx.yml /root/mediamtx/mediamtx.yml 2>/dev/null | head -1)
[ -z "$CFG" ] && CFG=$(find / -xdev -name mediamtx.yml -not -path "/proc/*" 2>/dev/null | head -1)
[ -n "$CFG" ] || { echo "!! mediamtx.yml not found"; exit 1; }
DIR=$(dirname "$CFG")
echo "MediaMTX config: $CFG"

# --- 1. Helper: copy cPanel's current certificate for MediaMTX, restart
#        MediaMTX when it has changed. Cron runs it every night.
cat > "$DIR/update-cert.sh" <<'EOF'
#!/bin/bash
DOMAIN=stream.norisvue.com
DIR=$(dirname "$(readlink -f "$0")")
SRC=""
for f in /var/cpanel/ssl/apache_tls/*/combined; do
  [ -f "$f" ] || continue
  openssl x509 -noout -checkend 0 -in "$f" >/dev/null 2>&1 || continue
  # Skip cPanel's temporary self-signed certificate: browsers reject it.
  [ "$(openssl x509 -noout -issuer -in "$f" | cut -d= -f2-)" = \
    "$(openssl x509 -noout -subject -in "$f" | cut -d= -f2-)" ] && continue
  openssl x509 -noout -text -in "$f" 2>/dev/null | grep -q "DNS:$DOMAIN\b" && SRC="$f"
done
[ -n "$SRC" ] || { echo "!! No valid cPanel certificate found for $DOMAIN (run AutoSSL in cPanel > SSL/TLS Status)"; exit 1; }
cmp -s "$SRC" "$DIR/stream.pem" && exit 0
OWNER=$(ps -o user= -C mediamtx | head -1)
install -m 600 -o "${OWNER:-root}" "$SRC" "$DIR/stream.pem"
echo "Certificate copied from $SRC"
[ "$1" = "--no-restart" ] || systemctl restart mediamtx
EOF
chmod +x "$DIR/update-cert.sh"
"$DIR/update-cert.sh" --no-restart || exit 1
[ -f "$DIR/stream.pem" ] || { echo "!! Certificate copy failed"; exit 1; }

# --- 2. Point MediaMTX at it (old config kept as mediamtx.yml.bak).
cp "$CFG" "$CFG.bak"
sed -i -E '/^#?[[:space:]]*hls(Encryption|ServerKey|ServerCert):/d' "$CFG"
printf '\nhlsEncryption: yes\nhlsServerKey: %s/stream.pem\nhlsServerCert: %s/stream.pem\n' \
       "$DIR" "$DIR" >> "$CFG"

# --- 3. Check every night at 04:00 for a renewed certificate.
echo "0 4 * * * root $DIR/update-cert.sh" > /etc/cron.d/mediamtx-cert

# --- 4. Restart MediaMTX and show the new expiry date.
if systemctl restart mediamtx 2>/dev/null; then
  sleep 3
  printf "Port 8888 certificate now valid until: "
  echo | openssl s_client -connect 127.0.0.1:8888 -servername "$DOMAIN" 2>/dev/null \
       | openssl x509 -noout -enddate | cut -d= -f2
else
  echo "!! Config updated, but there is no systemd service called 'mediamtx'."
  echo "   Restart MediaMTX the way you normally start it."
fi
