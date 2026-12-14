-- ============================================================
--  NORIS CCTV — move the stream server name to the new domain
--      stream.norissolutions.com  ->  stream.norisvue.com
--
--  Only the stored stream server name changes. The database itself
--  (name, user, password, every other table and row) stays the same.
--
--  Run once, AFTER stream.norisvue.com resolves to the VPS and has a
--  valid certificate (see vps/fix_stream_cert.sh):
--    phpMyAdmin -> norissolutions_cctv -> SQL -> paste -> Go
-- ============================================================

-- See what will change:
SELECT id, name, public_ip, stream_host
FROM dvrs
WHERE public_ip LIKE '%stream.norissolutions.com%'
   OR stream_host LIKE '%stream.norissolutions.com%';

-- Sites set up in "push" mode keep the stream server in public_ip.
UPDATE dvrs
SET public_ip = REPLACE(public_ip, 'stream.norissolutions.com', 'stream.norisvue.com')
WHERE public_ip LIKE '%stream.norissolutions.com%';

-- Sites given a stream server by hand on the DVR page.
UPDATE dvrs
SET stream_host = REPLACE(stream_host, 'stream.norissolutions.com', 'stream.norisvue.com')
WHERE stream_host LIKE '%stream.norissolutions.com%';

-- Check: nothing should still point at the old name.
SELECT id, name, public_ip, stream_host, stream_port, stream_scheme FROM dvrs;
