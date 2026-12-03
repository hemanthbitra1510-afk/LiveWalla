-- ============================================================
--  NORIS CCTV — remote preview: per-recorder streaming server
--
--  Adds optional VPS stream fields to dvrs. A DVR with these set
--  serves preview from the VPS; empty falls back to the global
--  default in config.php ('stream' block) or the site public_ip.
--
--  Run once in phpMyAdmin -> norissolutions_cctv -> SQL.
-- ============================================================

ALTER TABLE dvrs
  ADD COLUMN IF NOT EXISTS stream_host   VARCHAR(190) NOT NULL DEFAULT ''    AFTER site_scheme,
  ADD COLUMN IF NOT EXISTS stream_port   INT          NOT NULL DEFAULT 8888  AFTER stream_host,
  ADD COLUMN IF NOT EXISTS stream_scheme ENUM('http','https') NOT NULL DEFAULT 'https' AFTER stream_port;

-- Check:
--   SHOW COLUMNS FROM dvrs LIKE 'stream%';
