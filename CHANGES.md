# NORIS CCTV — full project with remote preview

This is your complete project with the remote-preview changes already applied.
Everything else is exactly as you had it.

## What was added

**Customers get preview from anywhere, automatically.** Previously the app built
each preview URL from the site's own Public IP, which only works on that local
network. Now it serves through the VPS (stream.norissolutions.com), reachable
from any location.

### 1. Automatic — one config line covers every camera
`backend/config/config.php` now has a `stream` block:
```php
'stream' => [
    'host'   => 'stream.norissolutions.com',
    'port'   => 8888,
    'scheme' => 'https',
],
```
Every camera previews through the VPS with no per-recorder setup. Set
`'host' => ''` to turn it off and revert to the old site-IP behaviour.

### 2. Optional per-recorder override
A recorder can point at a different streaming server via the new "Streaming
server" section in its form. Needs the DB migration (below). Leave it blank and
the recorder just uses the global default from step 1.

## Files changed vs your original

```
backend/config/config.php                 + stream default block
backend/services/StreamUrl.php            VPS URL logic (per-DVR + global fallback)
backend/controllers/LiveController.php    passes the global default
backend/controllers/CameraController.php  passes the global default (2 spots)
backend/controllers/DvrController.php     saves the per-recorder stream fields
backend/models/Dvr.php                    carries the per-recorder stream fields
backend/database/migration_stream_host.sql   NEW — adds stream_host/port/scheme to dvrs
frontend/src/pages/DvrManagement.jsx      NEW "Streaming server" form section
frontend/dist/                            rebuilt with the above
```

New operational files:
```
site-scripts/push_to_vps.bat   push a camera up to the VPS (run on each site PC)
vps/mediamtx.yml               MediaMTX settings for the VPS
```

Also fixed in passing: `frontend/public/logo.png` was missing (the app referenced
/logo.png but it wasn't in public/, so the logo showed broken). It's now in place.

## Deploy

1. **DB** (only needed for the per-recorder override): phpMyAdmin → run
   `backend/database/migration_stream_host.sql`.
2. **Backend**: upload the changed `backend/` files over the existing ones. Then
   set your real `stream.host` in `config/config.php` (already set to
   stream.norissolutions.com).
3. **Frontend**: upload `frontend/dist/` to the web root. (Or `cd frontend &&
   npm install && npm run build` yourself.)
4. **VPS**: ensure MediaMTX accepts RTSP on 8554 and serves HLS over **https**
   on 8888 (see `vps/mediamtx.yml`).
5. **Each site PC**: run `site-scripts/push_to_vps.bat` per camera so the stream
   reaches the VPS.

Full detail in `AUTOMATIC_PREVIEW_GUIDE.md` and `REMOTE_PREVIEW_GUIDE.md`.

## The one non-automatic step

Config points every viewer at the VPS, but something must push each site's
streams onto it — that's `push_to_vps.bat`, run inside each customer network. To
make even that hands-off, fold the push into your setup tool so it starts when a
camera is installed.

## IMPORTANT — rotate your secrets

Your `frontend/.env` in the uploaded project contained the live **DB password,
JWT secret, and crypto key** in cleartext. I removed them from this package, but
they have already travelled in the earlier uploads. Rotate all three:
- MySQL password for `norissolutions_NorisQCS`
- `JWT_SECRET`
- `CRYPTO_KEY`  (note: changing this invalidates stored encrypted DVR passwords —
  re-enter DVR passwords after rotating, or rotate it during a maintenance window)
