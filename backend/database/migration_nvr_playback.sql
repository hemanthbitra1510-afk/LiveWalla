-- ============================================================
-- Add NVR playback fields to dvrs.
-- Live keeps using the existing camera relay (unchanged).
-- Playback uses these NVR fields (the recorder that stores footage).
-- Fill them once per DVR; leave blank to skip playback for that DVR.
-- ============================================================
ALTER TABLE dvrs
  ADD COLUMN nvr_ip        VARCHAR(64)  DEFAULT NULL AFTER local_ip,
  ADD COLUMN nvr_port      INT          DEFAULT 554  AFTER nvr_ip,
  ADD COLUMN nvr_user      VARCHAR(64)  DEFAULT NULL AFTER nvr_port,
  ADD COLUMN nvr_pass_enc  TEXT         DEFAULT NULL AFTER nvr_user,
  ADD COLUMN nvr_brand     VARCHAR(32)  DEFAULT NULL AFTER nvr_pass_enc;
