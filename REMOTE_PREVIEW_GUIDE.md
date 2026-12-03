# Remote preview via stream.norissolutions.com

Goal: see live preview from **any location**, not just on the site's own network.

## Why it didn't work before

The app built the HLS URL from the DVR's **Public IP** only — the site's own
address. Inside the building that resolves to `192.168.0.150:8080` and plays.
From anywhere else, a phone can't reach a `192.168.x.x` address, so there's no
preview. That URL is LAN-only by nature.

The fix routes preview through the **VPS**: the site PC pushes each stream up to
MediaMTX on `stream.norissolutions.com`, and the app plays it from there — which
is reachable from anywhere.

## What changed in the code (all additive — existing setups untouched)

A DVR can now carry an optional **streaming server**. When set, the app serves
that DVR's cameras from the VPS; when blank, it serves from the Public IP exactly
as before.

| File | Change |
|---|---|
| `backend/database/migration_stream_host.sql` | adds `stream_host`, `stream_port`, `stream_scheme` to `dvrs` |
| `backend/services/StreamUrl.php` | if `stream_host` set → build VPS URL, else original behaviour |
| `backend/models/Dvr.php` | carries the 3 new fields in select/insert/update |
| `backend/controllers/DvrController.php` | reads the 3 fields from the form |
| `frontend/src/pages/DvrManagement.jsx` | new optional "Streaming server" section in the recorder form |

Nothing else changed. A DVR with a blank stream host behaves identically to now.

---

## Install

### 1. Database (once)
phpMyAdmin → `norissolutions_cctv` → SQL → paste `migration_stream_host.sql` → Go.

### 2. Backend
Upload over the existing files:
- `backend/services/StreamUrl.php`
- `backend/models/Dvr.php`
- `backend/controllers/DvrController.php`

### 3. Frontend
Replace `src/pages/DvrManagement.jsx`, then `npm run build` and upload `dist/`.
(A prebuilt `dist/` is included in this package if you prefer.)

### 4. VPS — MediaMTX must accept pushes and serve HLS
On the VPS, make sure MediaMTX has (see `vps/mediamtx.yml`):
- RTSP ingest on **8554**
- HLS output on **8888** with `hlsAllowOrigin: "*"`
- **HTTPS on 8888** (cert for stream.norissolutions.com), or a reverse proxy
  adding https in front. This is mandatory — the app is https and a browser
  refuses to load an http stream into an https page.

Open ports **8554** (ingest) and **8888** (HLS) in the VPS firewall.

### 5. Site PC — push each camera up
Run `site-scripts/push_to_vps.bat` (one copy per camera). Edit the top:
```
set STREAM=nspldammaiguda_cam2
set RTSP=rtsp://admin:Admin.123%%24@192.168.0.12:554/cam/realmonitor?channel=1&subtype=0
set VPS=stream.norissolutions.com
```
The `STREAM` name must match the camera's `stream_name` in the app. Run it in
**CMD, not PowerShell**. This can run alongside your existing IIS relay — IIS
keeps serving the LAN, the push serves the internet.

### 6. Point the DVR at the VPS
In the website, edit the recorder → **Streaming server** section:
- Stream host: `stream.norissolutions.com`
- Stream port: `8888`
- Scheme: `https`

Save. Every camera under that recorder now previews from the VPS.

Or by SQL:
```sql
UPDATE dvrs SET stream_host='stream.norissolutions.com',
                stream_port=8888, stream_scheme='https'
WHERE id = 1;
```

---

## Verify

1. On the VPS, confirm the stream arrived:
   `curl http://localhost:9997/v3/paths/list` — your stream name should show
   `ready: true`.
2. In a browser on **mobile data** (Wi-Fi off), open:
   `https://stream.norissolutions.com:8888/nspldammaiguda_cam2/index.m3u8`
   It should download/play.
3. Open the app from mobile data → Live View → preview should show.

If step 2 works but the app doesn't, hard-refresh so the new JS loads, and check
the DVR's Streaming server fields are saved.

---

## Checklist if preview is still black

| Check | |
|---|---|
| Push running on site PC? | `tasklist \| findstr ffmpeg` — one per pushed camera |
| Stream reached VPS? | MediaMTX path list shows it `ready: true` |
| HLS reachable? | the `:8888/...m3u8` URL plays in a browser on mobile data |
| Mixed content? | app is https, so the stream MUST be https — check F12 console |
| Right URL? | F12 → Network shows `stream.norissolutions.com`, not `192.168.x.x` |
| CORS? | MediaMTX `hlsAllowOrigin: "*"` set |

The most common remaining blocker is **HTTPS on 8888**: if the stream is served
over http, the https app silently refuses it and the preview stays black.
