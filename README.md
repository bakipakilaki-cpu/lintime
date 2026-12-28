# LinTime

Free, open source screen time for Linux. A parent sets the limits from any phone or computer; the child sees how much time is left and can ask for more.

**Site and dashboard:** https://lintime.web.app (srpski, English, русский)

## Install

On the child's computer, from an admin account:

```bash
curl -fsSL https://lintime.web.app/install.sh | sudo bash
```

Pick the child's user, enter your email and a screen time code. The link in the email shows a 6-digit code; type it into the setup window. It lasts 24 hours. The child's user must not be an admin (no `sudo`), or they could simply remove the program.

Needs systemd, Python 3.9+ and GTK 3. The installer knows apt, dnf, pacman and zypper. Tested on Ubuntu 24.04 with GNOME on Wayland and with Openbox on X11. KDE, Sway and Hyprland have code paths but have not been tried on a real computer yet. On GNOME, sign the child out and in once after installing.

Remove with `sudo lintime uninstall`, or from the dashboard.

## What it does

- Daily limit and allowed hours, the same for all days or different for each one, down to the minute; limits and blocks per app and per website, terminal block.
- Optional filter for adult and dangerous websites, through [Cloudflare for Families](https://one.one.one.one/family/).
- **Lin Desktop** replaces the screen when time is up, when a parent turns the time off, or when school mode is on. It holds only the things a parent marked *always allowed*. The child can still log in; the account is never closed.
- Its sky follows the time of day, and the child earns a star for each day they stop before the time runs out.
- “Secured by LinTime” on the login screen (GNOME 45 or newer).
- **Lin Browser** opens only the websites on the parent's list. **Lin Calculator** is included.
- School mode by weekday, all day or between two times. Optional.
- The child can ask for any amount of time, for the computer or for one app, for a website or a new program. The parent answers from the dashboard and can allow less or more than asked.
- Optional notification on the parent's phone when the child asks for more time. Turn it on in Settings, on each phone. An iPhone needs the site added to the home screen first.
- History by day and week, with the average compared to the week before.
- The parent can view the screen, never control it. The child always sees a label while that happens.
- Several computers per family, and several parents or guardians, each with their own email and code.
- Signed automatic updates from GitHub Releases.

## Good to know

- Website blocks apply to every user of that computer, not only the child.
- The adult filter sends the names of all websites the computer opens to Cloudflare, over an encrypted connection. While it is on, names that only a home router or a company network knows do not open. It does not clean up picture results in search engines, and a VPN or Tor goes around it. If Cloudflare cannot be reached, the filter lets go instead of cutting off the internet, and the dashboard says so.
- One child per computer for now. Time in always allowed apps does not count toward the limit.
- An always allowed app is trusted. Do not allow one that can open web pages inside itself.
- Blocks stop ordinary use. Someone who can boot from a USB stick can get around any program like this one; set a firmware password if that matters.
- The public server runs on the free Firebase plan, which allows 100 connections at the same time. For more, run your own project: change the values in `web/src/fb.js` and `agent/lintime/common.py`.

## Privacy

The dashboard stores app and website names with minutes, app icons, requests and the computer's name. Phone notifications go from the child's computer to the phone's own push service (Google, Mozilla, Apple or Microsoft) and carry no text, so that service does not learn what they are about. A screen picture is sent only while a parent is watching and is deleted when they stop. Data is in Firebase Realtime Database, protected by `database.rules.json`. The code is kept on the child's computer only as a salted PBKDF2 hash.

## Development

| Folder | What |
| --- | --- |
| `agent/` | the program on the child's computer (Python, no extra packages) |
| `web/` | site and dashboard (Preact, Vite) |
| `database.rules.json` | who may read and write what |
| `tests/` | rule tests and a whole-system test on a Linux container |
| `scripts/release.sh` | builds and signs a release |

```bash
firebase emulators:start --only auth,database   # local Firebase
node --test tests/rules.test.mjs                # after npm ci in web/
cd web && npm run dev
```

MIT license. Font: Onest, SIL Open Font License.
