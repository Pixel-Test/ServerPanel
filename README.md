<div align="center">

[🇩🇪 Deutsch](README.de.md) | **🇬🇧 English**

<img src="screenshots/banner.png" alt="ServerPanel – your home server, one screen (screenshot of the German interface)" width="100%">

<br>

![Release](https://img.shields.io/github/v/release/Pixel-Test/ServerPanel?color=FF7B35&label=Release)
![Python 3](https://img.shields.io/badge/Python-3-3776AB?logo=python&logoColor=white)
![No dependencies](https://img.shields.io/badge/Dependencies-none-2BC46F)
![Debian and Ubuntu](https://img.shields.io/badge/Debian%20%2F%20Ubuntu-A81D33?logo=debian&logoColor=white)
![Interface German and English](https://img.shields.io/badge/Interface-German%20%2F%20English-FF7B35)
![Phone and PC](https://img.shields.io/badge/Phone%20%26%20PC-light%20%2F%20dark-5B94F0)

**Backup, disks, NAS, game servers and websites at a glance: a web panel for your Linux home server – simple, easy to understand, in a single file.**

[Quick start](#quick-start) · [Features](#what-it-can-do) · [Pictures](#pictures) · [Security](#security) · [Install](#install) · [Changelog](CHANGELOG.md)

<br>

<img src="screenshots/hero.png" alt="ServerPanel on PC and phone (German interface)" width="900">

</div>

---

## Quick start

Paste this on the server and press Enter. The installer first asks for the language (1 = Deutsch, 2 = English):

```bash
curl -fsSL https://raw.githubusercontent.com/Pixel-Test/ServerPanel/main/install.sh | sudo bash
```

Then open `http://<YOUR-SERVER-IP>:8080` in your browser and log in with your Linux user. The command verifies the SHA-256 checksum of the release before it installs anything. [All ways and notes](#install)

## Why ServerPanel?

A home server should just run, without you having to be a Linux pro. ServerPanel shows you at a glance whether everything is fine and explains every step in plain words: what happens and why.

- 📦 **Just one file.** Only Python 3, no database, no Docker, no packages up front.
- 🔑 **Normal Linux login.** Log in with your server user, no second password.
- 📱 **Phone and PC.** The interface adapts, light or dark.
- 🌍 **German and English.** You choose the language during installation. In the panel you can switch it at any time under Server → "Sprache / Language", effective immediately and saved. Telegram messages follow the same language.

## What it can do

| | Area | What you can do |
|---|---|---|
| 📊 | **Overview** | Load, temperature, network, disk state and warnings at a glance. The start page can be arranged as you like. |
| 💾 | **Backup** | One click sets everything up: back up the whole system or only certain folders, schedule, compression, restore, emergency assistant for the whole server. |
| 🩺 | **Disks** | Health (SMART) explained clearly, sleep mode, self-tests, clone the system to a new disk – with a test run that changes nothing. |
| 🗄️ | **NAS** | Combine disks into one storage (mirror/RAID), users and shares for Windows, Mac and Linux, disks sleep when nobody is using them. |
| 🎮 | **Games** | Create and start Minecraft servers (Paper, Purpur, Fabric, Vanilla), console, players, plugins, files, backups. |
| 🌐 | **Websites** | Publish your own sites through nginx, upload and download files, password protection, HTTPS, Cloudflare tunnel – without opening ports in your router. |
| 🛡️ | **Network and firewall** | Network cards and IP address, firewall, connection check, Wake-on-LAN, ping and DNS tools. |
| 🔐 | **Remote access** | Secure access while away through a VPN (NetBird), without opening ports in your router. |
| ⚙️ | **Services** | Start, stop, switch autostart, read logs. |
| 👥 | **Users and files** | Manage users and groups, change file permissions with a click. |
| ⚡ | **Server** | Restart and shut down, fan control, power and eco mode, updates, back up settings, phone notifications via Telegram. |

## Pictures

<table>
<tr>
<td width="50%"><img src="screenshots/fenster-backup.png" alt="Backup"><br><sub><b>Backup</b> with schedule and restore</sub></td>
<td width="50%"><img src="screenshots/fenster-festplatten.png" alt="Disks"><br><sub><b>Disk</b> health explained clearly</sub></td>
</tr>
<tr>
<td width="50%"><img src="screenshots/fenster-dienste.png" alt="Services"><br><sub><b>Services:</b> start, stop, autostart</sub></td>
<td width="50%"><img src="screenshots/fenster-netzwerk.png" alt="Network"><br><sub><b>Network</b> with IP address and firewall</sub></td>
</tr>
<tr>
<td width="50%"><img src="screenshots/fenster-spiele.png" alt="Games"><br><sub><b>Games:</b> Minecraft server with key figures</sub></td>
<td width="50%"><img src="screenshots/fenster-webseiten.png" alt="Websites"><br><sub><b>Websites</b> with tunnel and HTTPS</sub></td>
</tr>
<tr>
<td width="50%"><img src="screenshots/fenster-nas.png" alt="NAS"><br><sub><b>NAS</b> with mirror and shares</sub></td>
<td width="50%"><img src="screenshots/fenster-hell.png" alt="Light theme"><br><sub><b>Light or dark:</b> as you like it</sub></td>
</tr>
</table>

<div align="center">

<img src="screenshots/handys.png" alt="ServerPanel on the phone" width="900">

<sub>Everything works on the phone too.</sub>

</div>

<sub>All pictures show sample data from a test environment, no real servers, names or addresses. The pictures show the German interface; the panel looks the same in English. ServerPanel is still young and has not been tested on every kind of hardware: please report bugs as an issue.</sub>

## Install

You need a Debian server (or a Debian-like system with systemd) and Python 3.

### Easiest: one command

This command always fetches the **latest release** from GitHub, verifies its SHA-256 checksum (file `SHA256SUMS` of the same release) and sets it up. It only installs if the checksum matches. Paste it on the server and press Enter:

```bash
curl -fsSL https://raw.githubusercontent.com/Pixel-Test/ServerPanel/main/install.sh | sudo bash
```

To update, run the same command again, or use Server → "New version" in the panel. The in-panel update uses the same source and the same checksum.

**Important:** this only works while the GitHub repository is **public** and has at least one release with the files `serverpanel.py` and `SHA256SUMS` (create with `python3 bauen.py && python3 release.py`). For a private repository GitHub only returns "404" without an access key. Be careful with any command containing `| sudo bash`: it runs foreign code as administrator. If you want to read it first, download [`install.sh`](install.sh), look at it and start it with `sudo bash install.sh`. With `bash install.sh --nur-laden` (or `--download-only`) it only downloads and verifies, nothing is installed. You can preset the language (then nothing is asked): `sudo bash install.sh --lang en` or `SERVERPANEL_LANG=en`.

### By hand

1. Download [`serverpanel.py`](serverpanel.py) to your server.
2. Start it as administrator:

   ```bash
   sudo python3 serverpanel.py
   ```

   The panel installs itself and starts as a service, also after a reboot.
3. On first setup the program asks for the language (default German) and the port (Enter = 8080). Then open `http://<YOUR-SERVER-IP>:PORT` in your browser and log in with your Linux user. Change the port later: `sudo python3 serverpanel.py --port 9000`

### Update

Put the new file on the server and run the same command again:

```bash
sudo python3 serverpanel.py
```

### Uninstall

```bash
sudo python3 serverpanel.py uninstall
```

## Logging in

You log in with the **user name and password of a normal Linux user** of your server, the same data as for SSH. There is no separate ServerPanel account.

- Administrators (root and everyone in the group `sudo`) may do everything, other users less.
- Accounts without a password, locked accounts and system accounts cannot log in. Set a password: `sudo passwd USER`.
- If logging in does not work, this command shows the reason on the server:

  ```bash
  sudo python3 /usr/local/bin/serverpanel anmeldecheck USER
  ```

## Security

- The panel is meant for your **home network**. Do **not** forward the port to the internet in your router.
- To reach it while away, use a VPN or a tunnel (in the panel under **Remote access**).
- New versions are checked with a SHA-256 checksum before installation.
- Only users that exist on the server can log in. Administrators may do everything, normal users less.
- The project was tested carefully but has not been audited by third parties. Make a backup before big operations (cloning, formatting).

## Contributing and help

- Found a bug or have a wish? Please open an [issue](https://github.com/Pixel-Test/ServerPanel/issues/new/choose); the templates are bilingual (German/English).
- Please do **not** report security vulnerabilities publicly, but as described in [SECURITY.md](SECURITY.md).
- What has changed is listed in the [CHANGELOG](CHANGELOG.md).

## For developers

A single file, `serverpanel.py`, is shipped. The code is edited in `src/`, and `serverpanel.py` is built from it:

```
src/reihenfolge.txt   which files are put together, and in which order
src/py/               the server (one topic per file, e.g. netzwerk.py, firewall/, spiele/, nas/)
src/web/              the interface (css/ and js/, one file per page)
```

- Only change files in `src/`. The build script detects direct changes to `serverpanel.py` and aborts.
- The files in `src/py/` are sections of one program, not separate modules: they do not import each other.
- `python3 bauen.py` builds `serverpanel.py`.
- The program's texts are German in the code. English comes from the table `src/py/sprache_en.py` (German text → English text, `{}` stands for inserted values); `src/py/sprache.py` (server) and `src/web/js/sprache.js` (browser) apply it. A new visible text needs an entry there. `{}` matches any text, `{#}` only a number with an optional unit.
- `python3 pruefen_sprache.py` checks all texts in `src/` against that table and lists every German text without an English translation (exit code 1 if any; `--alle` shows everything). Run it after every change to texts. It needs `node` and `npm install acorn` for the JavaScript templates.
- You can try the panel without installing it:

  ```bash
  SERVERPANEL_DIR=/tmp/spdata SERVERPANEL_PORT=8099 python3 serverpanel.py
  ```
