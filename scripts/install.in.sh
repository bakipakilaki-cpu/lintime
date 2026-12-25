#!/usr/bin/env bash
# LinTime installer. Read it first if you like: https://lintime.web.app/install.sh
# Removes with: sudo lintime uninstall
set -euo pipefail
main() {
  local base="${LINTIME_RELEASES:-https://github.com/bakipakilaki-cpu/lintime/releases/latest/download}"
  say() { printf '\033[1;32m%s\033[0m %s\n' 'LinTime:' "$*"; }
  die() { printf 'LinTime: %s\n' "$*" >&2; exit 1; }
  [ "$(id -u)" = 0 ] || die 'Pokreni sa sudo. / Run with sudo. / Запустите с sudo.'
  [ -d /run/systemd/system ] || die 'Potreban je Linux sa systemd. / A Linux system with systemd is required.'

  say 'potrebni programi / requirements'
  if command -v apt-get >/dev/null; then
    export DEBIAN_FRONTEND=noninteractive; apt-get update -qq || true
    apt-get install -y -qq python3 python3-gi python3-gi-cairo gir1.2-gtk-3.0 "$(apt-cache show gir1.2-webkit2-4.1 >/dev/null 2>&1 && echo gir1.2-webkit2-4.1 || echo gir1.2-webkit2-4.0)" x11-utils libxss1 openssl nftables curl ca-certificates >/dev/null
  elif command -v dnf >/dev/null; then dnf install -y -q python3 python3-gobject python3-cairo gtk3 webkit2gtk4.1 xprop libXScrnSaver openssl nftables curl
  elif command -v pacman >/dev/null; then pacman -S --noconfirm --needed python python-gobject python-cairo gtk3 webkit2gtk-4.1 xorg-xprop libxss openssl nftables curl
  elif command -v zypper >/dev/null; then zypper --non-interactive install python3 python3-gobject python3-gobject-Gdk python3-cairo typelib-1_0-Gtk-3_0 typelib-1_0-WebKit2-4_1 xprop libXss1 openssl nftables curl
  else die 'Ova distribucija nije podržana. / This distribution is not supported yet.'; fi
  python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' || die 'Potreban je Python 3.9+. / Python 3.9 or newer is required.'

  say 'preuzimanje / download'
  tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
  for f in lintime.tar.gz lintime.tar.gz.sig; do curl -fsSL --retry 3 -o "$tmp/$f" "$base/$f" || die 'Preuzimanje nije uspelo. / Download failed.'; done
  cat > "$tmp/key.pem" <<'KEY'
@PUBLIC_KEY@
KEY
  openssl dgst -sha256 -verify "$tmp/key.pem" -signature "$tmp/lintime.tar.gz.sig" "$tmp/lintime.tar.gz" >/dev/null 2>&1 || die 'Potpis nije ispravan, prekidam. / Bad signature, stopping.'
  tar -xzf "$tmp/lintime.tar.gz" -C "$tmp" --no-same-owner

  local v; v="$(cat "$tmp/lintime/VERSION")"; [[ "$v" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || die 'VERSION?'
  say "instalacija / install $v"
  mkdir -p /opt/lintime; chmod 755 /opt/lintime; rm -rf "/opt/lintime/$v"; mv "$tmp/lintime" "/opt/lintime/$v"; chown -R root:root "/opt/lintime/$v"; chmod -R u=rwX,go=rX "/opt/lintime/$v"
  ln -sfn "/opt/lintime/$v" /opt/lintime/current
  /usr/bin/python3 -I /opt/lintime/current/run.py selftest >/dev/null || die 'Program se ne pokreće na ovom sistemu. / The program does not start on this system.'
  printf '#!/bin/sh\nexec /usr/bin/python3 -I /opt/lintime/current/run.py "$@"\n' > /usr/local/bin/lintime; chmod 755 /usr/local/bin/lintime
  /usr/local/bin/lintime place
  systemctl daemon-reload
  if [ -f /etc/lintime/config.json ]; then systemctl restart lintime; say 'ažurirano / updated'; return; fi
  if [ -n "${LINTIME_NO_SETUP:-}" ]; then return; fi
  /usr/local/bin/lintime setup
}
main "$@"
