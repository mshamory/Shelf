# Installing Shelf

Shelf runs on your own computer or home server: from the Windows installer, as a Docker
container, or from a checkout. The [website](https://mshamory.github.io/Shelf/#download)
links each download.

- [Windows](#windows)
- [Docker](#docker)
- [From source](#from-source)
- [Settings](#settings)
- [Installing Shelf as an app](#installing-shelf-as-an-app)

## Windows

Download `Shelf-Setup-….exe` from the [latest release](https://github.com/mshamory/Shelf/releases/latest)
and run it. It needs 64-bit Windows 10 or 11, and no administrator password, Python or
Docker. Shelf opens in your browser, and its icon stays next to the clock.

The installer isn't signed, so Windows shows "Windows protected your PC": choose *More info*,
then *Run anyway*. With Smart App Control on, Windows 11 may block it altogether.

The icon's menu opens Shelf and the library folder, and has:

- **Start when I sign in**: starts Shelf with Windows, without opening the browser.
- **Let my phone connect**: Shelf normally answers only this computer. This lets devices on your
  network in, with a password that Shelf makes up and shows you. The browser extension then
  needs it too.
- **Download version …**: appears when there's a newer release. Shelf asks GitHub once a day; to
  stop that, quit Shelf and set `"check_updates": false` in `desktop.json` (see below).

Running a newer installer updates Shelf and keeps everything. Uninstalling asks whether to keep
your books and reading progress or delete everything; keeping them is the default. They are in:

| Folder | What's in it |
| --- | --- |
| `%USERPROFILE%\Shelf Library` | Your `.wacz` and `.epub` files |
| `%LOCALAPPDATA%\Shelf` | The database (`data`), copies of it from before updates (`backups`), `shelf.log` and `desktop.json` |

Deleting everything removes these two folders with all that's in them, for good. Folders you set
yourself in `.env` (below) are left alone. To uninstall silently, run `unins000.exe /VERYSILENT`,
and add `/DELETEDATA` to delete the two folders too.

For the other settings, such as [machine translation](translation.md), put the variables
from [Settings](#settings) in a file named `.env` in `%LOCALAPPDATA%\Shelf`, one `NAME=value`
per line, and restart Shelf. The app sets the port and who can connect itself.

`windows/build.ps1` builds the installer.

## Docker

```sh
mkdir -p library data
cp ~/Downloads/*.wacz library/
docker compose up -d
```

This pulls the published image, `ghcr.io/mshamory/shelf` (for `linux/amd64` and
`linux/arm64`). `latest` is the newest release and `edge` follows `master`; set `SHELF_IMAGE`
to pick another tag, such as `SHELF_IMAGE=ghcr.io/mshamory/shelf:0.4`. To build from your
checkout instead, run `docker compose up -d --build`.

Then open <http://localhost:8000>. The library is scanned at startup and whenever you press
**Rescan library**. Uploaded files are saved to `library/uploads/`.

The container runs as UID 1000. Make sure the mounted folders are writable by that user, or
mount `library` read-only and set `SHELF_ALLOW_UPLOADS=false`.

Out of the box, anyone who can reach Shelf can use it. Before you let other devices in, read
[Signing in](signing-in.md).

## From source

```sh
git clone https://github.com/mshamory/Shelf.git
cd Shelf
uv sync
uv run shelf            # http://localhost:8000, uses ./library and ./data
```

This needs Python 3.12 and [uv](https://docs.astral.sh/uv/). Each
[release](https://github.com/mshamory/Shelf/releases) also has a wheel you can install with
`pip install shelf-*.whl`.

## Settings

Shelf is set up with environment variables: in `compose.yaml` for Docker, or in `.env` for
the Windows app and a checkout.

| Variable               | Default    | Description                                       |
| ---------------------- | ---------- | ------------------------------------------------- |
| `SHELF_LIBRARY_DIR`    | `/library` | Folder scanned (recursively) for `.wacz`/`.epub`  |
| `SHELF_DATA_DIR`       | `/data`    | SQLite database and cover images                  |
| `SHELF_SCAN_ON_STARTUP`| `true`     | Scan the library when the server starts           |
| `SHELF_ALLOW_UPLOADS`  | `true`     | Allow uploading WACZ/EPUB files in the web UI     |
| `SHELF_FETCH_COVERS`   | `true`     | Download cover images that aren't in the archive  |
| `SHELF_DEFINITIONS`    | `true`     | The reader's **Define** button (asks Wiktionary)  |
| `SHELF_PORT`           | `8000`     | Port to listen on                                 |
| `SHELF_TRANSLATOR`     |            | `libretranslate`, `deepl`, `google` or `azure` (see [Machine translation](translation.md)) |
| `SHELF_TRANSLATOR_URL` |            | Your LibreTranslate server, e.g. `http://libretranslate:5000` |
| `SHELF_TRANSLATOR_KEY` |            | The service's API key                             |
| `SHELF_TRANSLATOR_REGION` |         | Azure: your Translator resource's region          |
| `SHELF_TRANSLATE_TO`   | `en`       | The language to translate into                    |
| `SHELF_PASSWORD`       |            | Require this password (see [Signing in](signing-in.md)) |
| `SHELF_AUTH_HEADER`    |            | Header a login proxy puts your name in, e.g. `Remote-User` |
| `SHELF_TRUSTED_PROXIES`| `127.0.0.1,::1` | Addresses or networks of your reverse proxy   |
| `SHELF_ALLOWED_HOSTS`  |            | Names Shelf is opened by, e.g. `localhost,127.0.0.1` (see [Signing in](signing-in.md)) |

## Installing Shelf as an app

Shelf can be installed as an app from the browser on a phone or computer: in Chrome or
Edge, *Install app* or *Add to Home screen* in the menu; in Safari on an iPhone or iPad,
*Share* → *Add to Home Screen*. It then opens full screen, without the browser's address bar.

Browsers allow this only over https, or on `localhost`, so on your network serve Shelf through
a reverse proxy with a certificate. The same goes for
[reading offline](reading.md#reading-offline).
