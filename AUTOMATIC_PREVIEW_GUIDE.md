# Automatic preview for all customers (one config change)

You do **not** have to set the streaming server on each recorder. Set it once in
config and every camera — for every customer — previews from the VPS
automatically.

## The one change that does it

Open `backend/config/config.php` and add the `stream` block (already added in the
copy in this package):

```php
    'app' => [
        'name'  => 'NORIS CCTV',
        'debug' => false,
    ],

    // Default streaming server (VPS). Set once — every camera uses it.
    'stream' => [
        'host'   => 'stream.norissolutions.com',
        'port'   => 8888,
        'scheme' => 'https',
    ],
];
```

That's it. From then on, `StreamUrl` builds every camera's preview as:

```
https://stream.norissolutions.com:8888/<stream_name>/index.m3u8
```

which is reachable from anywhere, so customers see preview on mobile data, other
offices, any network.

## How the priority works

For each camera the preview URL is chosen in this order:

1. **That recorder's own Streaming server** (if an admin filled it in) — wins.
2. **The global default above** — used for everything else. ← this is the automatic part
3. **The site's Public IP** — only if the global host is left empty (old behaviour).

So the global default is the automatic path; the per-recorder field is just an
override for a site that pushes somewhere different. Leave the per-recorder field
blank on every DVR and they all ride the global default.

## Files in this package

| File | Change |
|---|---|
| `backend/config/config.php` | the `stream` block above |
| `backend/services/StreamUrl.php` | falls back to the global default |
| `backend/controllers/LiveController.php` | passes the default in |
| `backend/controllers/CameraController.php` | passes the default in (2 spots) |

Upload these four over the existing files. No database change, no frontend
change needed for the automatic behaviour. (If you also want the per-recorder
override field visible in the form, use the earlier `vps-preview` package too —
but it's optional.)

## The one thing that is NOT automatic

The code now points everyone at the VPS, but something still has to put each
site's streams **onto** the VPS. That's the push, and it runs per site PC:

- Run `push_to_vps.bat` (from the earlier package) for each camera, or fold the
  push into your existing setup tool so it starts automatically.
- On the VPS, MediaMTX must accept the push (8554) and serve HLS over **https**
  on 8888.

Without the push, the app will correctly build a VPS URL but there'll be nothing
behind it. The push is the one per-site step that can't be done from config,
because it originates inside each customer's network.

## To turn it off

Set `'host' => ''` in the `stream` block. Every camera instantly reverts to
serving from its site's Public IP, exactly as before.

## Verify

1. Set the config, upload.
2. Make sure a site is pushing (its stream shows `ready` in MediaMTX).
3. Open the app on mobile data → Live View → preview should show for that
   camera with no per-recorder setup.
