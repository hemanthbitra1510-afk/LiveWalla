# NORIS CCTV

Multi-site live camera viewing. Cameras stream from each site to a web app your
customers sign in to. Playback is not included in this version.

```
backend/    PHP API (no framework, PDO, JWT auth)
frontend/   React + Vite web app
tools/      NorisCameraSetup — the one-click Windows installer
docs/       Install guide and a plain-English user guide
```

---

## How it works

```
Camera ──RTSP──► site PC (ffmpeg) ──HLS──► IIS :8080 ──► browser
```

A small program on each site converts the camera feed into a format browsers can
play, and IIS serves it. The website stores which cameras exist and where to find
their video.

**The one rule that matters:** the folder on the site PC, the URL path, and the
camera's *stream name* in the website must all be identical. The setup tool keeps
them in sync for you.

Stream names are unique **per company**, so two different customers can both have
a camera called `cam1`.

---

## Install (about 15 minutes)

### 1 · Database

Create a MySQL/MariaDB database, then import:

```
backend/database/schema.sql
```

### 2 · Backend

Upload the `backend/` folder to your web space, e.g.
`public_html/cctv.example.com/backend/`.

Edit `backend/config/config.php`:

| Setting | What to put |
|---|---|
| `db` | Your database name, user and password |
| `jwt.secret` | A long random string (32+ characters) |
| `crypto.key` | A different long random string — encrypts recorder passwords |

Check it works — this should return `{"success":true,...}`:

```
https://cctv.example.com/backend/health
```

### 3 · Frontend

```bash
cd frontend
npm install
npm run build
```

Upload everything inside `frontend/dist/` to your web root.

If the app and API are on the same domain, no configuration is needed. Otherwise
create `frontend/.env` before building:

```
VITE_API_BASE=https://cctv.example.com/backend
```

Single-page apps need unknown paths sent to `index.html`. Add this `.htaccess`
next to `index.html`:

```apache
RewriteEngine On
RewriteCond %{REQUEST_FILENAME} !-f
RewriteCond %{REQUEST_FILENAME} !-d
RewriteRule ^ index.html [L]
```

### 4 · Build the setup tool (once)

On any Windows PC with Python installed, double-click:

```
tools/build_exe.bat
```

You get `tools/dist/NorisCameraSetup.exe` — one file, copy it to any site PC.

---

## Adding a site

1. Copy `NorisCameraSetup.exe` to the PC at the camera site
2. Right-click it → **Run as administrator**
3. Sign in with the customer's account
4. Enter the camera details (or press **Scan network** to find cameras)
5. Click **Set up and start**

The tool then installs ffmpeg, installs and configures IIS, opens the firewall,
creates the folder, writes a start script, sets it to run at boot, registers the
site and camera in the website, and starts streaming.

Open Live View and the camera is there.

---

## Remote access

Cameras stream from the site PC, so viewers need to reach it.

**Site has a public IP** — forward port 8080 on the router to the site PC, then
set the recorder's *Public IP* to that address.

**Site has no public IP** (common on Indian broadband) — check with
`tracert -h 2 8.8.8.8`. If the second hop is a `10.x` or `100.64–127.x` address,
the connection is shared and port forwarding cannot work. Push the stream to a
server instead and point the recorder at that server.

**HTTPS note:** if your website uses `https://`, browsers block `http://` video.
Either give the site an SSL certificate, or serve the stream through a server
that already has one.

---

## Roles

| Role | Can do |
|---|---|
| Owner | Everything, including users and billing details |
| Manager | View cameras, edit cameras and sites |
| Viewer | View cameras only |

---

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `HTTP Error 404.3` | IIS doesn't know the video file types. The setup tool registers them; to do it manually add MIME types `.m3u8` → `application/vnd.apple.mpegurl` and `.ts` → `video/mp2t` |
| Tile says "Stream unavailable" | The streaming window on the site PC isn't running |
| `Failed to open file index0.ts` | The folder doesn't exist — create it before starting ffmpeg |
| Video stutters every 1–2 seconds | Keyframes don't line up. Use the converting command (`-g 50 -keyint_min 50 -sc_threshold 0`) rather than copy |
| Very low fps, laggy | An H.265 camera is overloading the PC. Switch that camera to **Sub** quality |
| Site's own camera view goes black | The camera ran out of connection slots. Use **Sub** quality for streaming |
| Signed out unexpectedly | Access tokens last an hour; the app renews them automatically. If it persists, check the server clock |
| Camera returns 401 | Wrong password. Passwords are case-sensitive |

---

## Notes for developers

- No Composer or vendor directory — the backend has zero dependencies
- Passwords: bcrypt for users, AES-256-GCM for recorder credentials
- Tokens: 1-hour access token, 30-day refresh token (hashed and revocable)
- Every table is scoped by `company_id`; queries always filter on it
- The API mounts at any base path (`/backend`, `/api`, or the web root)
