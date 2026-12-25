#!/bin/bash
# Test only: a real login session for the child on a virtual screen, viewable in the browser.
export DISPLAY=:1 XDG_SESSION_TYPE=x11 HOME=/home/dete
cd /home/dete
Xvfb :1 -screen 0 1280x800x24 -nolisten tcp &
for i in $(seq 1 50); do xdpyinfo >/dev/null 2>&1 && break; sleep .1; done
xsetroot -solid '#274B5C'
systemctl --user import-environment DISPLAY XDG_SESSION_TYPE 2>/dev/null
tint2 >/dev/null 2>&1 &
dunst >/dev/null 2>&1 &
exec openbox
