-- =====================================================================
--  Migration: IIS model — add site_scheme to dvrs, default IIS port 8080
--  Run this ONCE on your EXISTING live database (do NOT re-import schema.sql,
--  which would reset your data). Safe to run on MySQL 8 / MariaDB 10.4+.
-- =====================================================================

-- 1) Add the site_scheme column (http/https) if it doesn't exist.
--    (MariaDB/MySQL 8 support IF NOT EXISTS on ADD COLUMN.)
ALTER TABLE dvrs
  ADD COLUMN IF NOT EXISTS site_scheme ENUM('http','https')
  NOT NULL DEFAULT 'http' AFTER http_port;

-- 2) Point existing DVRs at their IIS port. If your DVRs were created with
--    http_port = 80 (the old default) but IIS runs on 8080, update them:
--    (edit per-DVR if some sites use a different port)
UPDATE dvrs SET http_port = 8080 WHERE http_port = 80;

-- 3) OPTIONAL — set each location's public IP so the app can build URLs.
--    Replace with your real site public IPs/DDNS hosts.
-- UPDATE dvrs SET public_ip = 'OFFICE_PUBLIC_IP' WHERE location = 'Office';
-- UPDATE dvrs SET public_ip = 'ANANT_PUBLIC_IP'  WHERE location = 'Anant';

-- Done. The backend's /live and /cameras now build:
--   {site_scheme}://{public_ip}:{http_port}/{stream_name}/index.m3u8
