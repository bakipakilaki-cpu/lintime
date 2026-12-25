#!/usr/bin/env bash
# Builds the signed release into release/. Then: scripts/release.sh --publish  puts it on GitHub Releases.
set -euo pipefail
cd "$(dirname "$0")/.."
v="$(cat agent/VERSION)"; out="${OUT:-release}"; mkdir -p "$out" web/public
rm -rf "$out/stage"; mkdir -p "$out/stage/lintime"
cp -R agent/run.py agent/VERSION agent/lintime agent/share LICENSE "$out/stage/lintime/"; cp keys/release.pub.pem "$out/stage/lintime/share/"
find "$out/stage" -name __pycache__ -prune -exec rm -rf {} +; find "$out/stage" -name .DS_Store -delete
COPYFILE_DISABLE=1 tar --no-xattrs -czf "$out/lintime.tar.gz" -C "$out/stage" lintime
openssl dgst -sha256 -sign keys/release.pem -out "$out/lintime.tar.gz.sig" "$out/lintime.tar.gz"
openssl dgst -sha256 -verify keys/release.pub.pem -signature "$out/lintime.tar.gz.sig" "$out/lintime.tar.gz"
echo "$v" > "$out/version.txt"; rm -rf "$out/stage"
python3 - <<'P'
key = open('keys/release.pub.pem').read().strip()
open('web/public/install.sh', 'w').write(open('scripts/install.in.sh').read().replace('@PUBLIC_KEY@', key))
P
bash -n web/public/install.sh; echo "LinTime $v -> $out ($(du -h "$out/lintime.tar.gz" | cut -f1 | tr -d ' '))"
if [ "${1:-}" = --publish ]; then gh release create "v$v" "$out"/lintime.tar.gz "$out"/lintime.tar.gz.sig "$out"/version.txt --repo bakipakilaki-cpu/lintime --title "LinTime $v" --generate-notes; fi
