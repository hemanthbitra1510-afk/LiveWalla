-- ============================================================
--  NORIS CCTV - add the "cpplus_new" brand (CP Plus, newer firmware)
--
--  Newer CP Plus cameras (e.g. CP-UNC-TA41L3C, firmware 2.860) serve live
--  video at  /video/live?channel=1&subtype=0  and answer 404 on the older
--  /cam/realmonitor path, so the "cpplus" brand cannot reach them.
--  Existing recorders keep their brand; nothing else changes.
--
--  Run once, BEFORE uploading the new backend files:
--    phpMyAdmin -> norissolutions_cctv -> SQL -> paste -> Go
-- ============================================================

ALTER TABLE dvrs
  MODIFY COLUMN brand ENUM('dahua','hikvision','cpplus','cpplus_new','uniview','secureye','generic')
                      NOT NULL DEFAULT 'dahua';

-- Check:
--   SHOW COLUMNS FROM dvrs LIKE 'brand';
