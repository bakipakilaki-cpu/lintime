FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update -qq && apt-get install -y -qq systemd systemd-sysv dbus dbus-user-session libpam-systemd sudo curl ca-certificates openssl xvfb openbox xterm x11-utils xdotool imagemagick polkitd fonts-noto-core python3 python3-gi python3-gi-cairo gir1.2-gtk-3.0 libxss1 sqlite3 >/dev/null
RUN useradd -m -s /bin/bash roditelj && usermod -aG sudo roditelj && useradd -m -s /bin/bash dete && echo 'dete:dete123' | chpasswd
STOPSIGNAL SIGRTMIN+3
CMD ["/sbin/init"]
