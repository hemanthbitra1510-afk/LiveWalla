# Backend changes — remote preview (for YOUR current backend)

These are made against the backend you just uploaded (the one with
`MiscControllers.php`, `middleware/`, `helpers/Response.php`, playback, etc.) —
not the older copy. Upload each file over the matching one, keep the paths.

## Important: which LiveController is real

Your autoloader maps `App\Controllers\LiveController` to **`MiscControllers.php`**
(line 28 of `config/autoload.php`). The standalone `controllers/LiveController.php`
is not the one that runs. So the live preview fix had to go into
`MiscControllers.php`. I patched both, but `MiscControllers.php` is the one that
matters — don't skip it.

## Files to upload (over the existing ones)

```
backend/config/config.php                 + 'stream' block (global VPS default)
backend/services/StreamUrl.php            VPS URL logic (per-DVR + global fallback)
backend/controllers/MiscControllers.php   live list passes the global default *
backend/controllers/CameraController.php  both live URLs pass the default
backend/controllers/DvrController.php     saves per-recorder stream fields
backend/controllers/LiveController.php    patched too (dead code, defensive)
backend/models/Dvr.php                    carries the per-recorder stream fields
backend/database/migration_stream_host.sql   NEW — run once in phpMyAdmin
```
\* the playback URL in `MiscControllers.php` is intentionally left serving from
the site, because playback isn't pushed to the VPS.

## Steps

1. **Run the migration** (only needed for the per-recorder override field):
   phpMyAdmin → `norissolutions_cctv` → SQL → paste
   `migration_stream_host.sql` → Go.

2. **Upload the 7 changed files** over the existing ones.

3. **Set the VPS host.** It's already set in `config.php`:
   ```php
   'stream' => [
       'host'   => env('STREAM_HOST', 'stream.norissolutions.com'),
       'port'   => (int) env('STREAM_PORT', '8888'),
       'scheme' => env('STREAM_SCHEME', 'https'),
   ],
   ```
   You can also set `STREAM_HOST=` in `backend/.env` to override without editing
   code. Set host to empty to disable and go back to the old site-IP behaviour.

## What happens after

Every camera's live preview URL becomes:

```
https://stream.norissolutions.com:8888/<stream_name>/index.m3u8
```

reachable from anywhere — no per-recorder setup. Priority per camera:

1. that recorder's own stream host (if set in the DVR form) — wins
2. the global default above — the automatic path
3. the site's public IP — only if the global host is blank (original behaviour)

Verified locally: live → VPS URL, per-DVR override → its own host, playback →
still the site. All files lint clean and keep your CRLF line endings.

## Two reminders

- **The push still has to run on each site PC.** This only points viewers at the
  VPS; something must push each stream onto it (the `push_to_vps.bat` from the
  earlier package). Without it the URL is correct but empty.
- **HLS on 8888 must be https**, or the https app silently blocks it (mixed
  content) and the preview stays black.

## Rotate your secrets

Your uploaded `config.php`/`.env` carry the live DB password, JWT secret and
crypto key in cleartext. They've travelled in these uploads — rotate all three
(changing CRYPTO_KEY invalidates stored DVR passwords, so re-enter them after).
