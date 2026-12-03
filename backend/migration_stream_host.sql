-- ============================================================
--  NORIS CCTV — serve live preview from the VPS (stream.norissolutions.com)
--
--  Problem: the HLS URL was always built from the DVR's public_ip, i.e. the
--  site's own address. That only works on the local network. From another
--  location the browser can't reach a private/LAN IP, so there's no preview.
--
--  Fix: an OPTIONAL streaming server per DVR. When set, the app plays the
--  stream from the VPS (which the site PC pushes to) instead of the site IP,
--  so preview works from anywhere. Leave it blank and nothing changes — the
--  DVR keeps serving from its own public_ip exactly as before.
--
--  Run once:  phpMyAdmin -> norissolutions_cctv -> SQL -> paste -> Go
-- ============================================================

ALTER TABLE dvrs
  ADD COLUMN IF NOT EXISTS stream_host   VARCHAR(190) NOT NULL DEFAULT ''    AFTER site_scheme,
  ADD COLUMN IF NOT EXISTS stream_port   INT          NOT NULL DEFAULT 8888  AFTER stream_host,
  ADD COLUMN IF NOT EXISTS stream_scheme ENUM('http','https') NOT NULL DEFAULT 'https' AFTER stream_port;

-- Point an existing site at the VPS (example — adjust the WHERE):
--   UPDATE dvrs
--   SET stream_host = 'stream.norissolutions.com',
--       stream_port = 8888,
--       stream_scheme = 'https'
--   WHERE id = 1;

-- Check:
--   SELECT id, name, public_ip, stream_host, stream_port, stream_scheme FROM dvrs;
