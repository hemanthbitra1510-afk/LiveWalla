-- ============================================================
--  NORIS CCTV — playback jobs
--
--  When someone asks for footage at a time, the backend queues a row
--  here. The on-site relay polls, runs ffmpeg to pull the recorder's
--  playback RTSP, and re-serves it as HLS (delete-segments, like live).
--  Nothing is stored on the PC.
--
--  Run once in phpMyAdmin -> norissolutions_cctv -> SQL.
-- ============================================================

CREATE TABLE IF NOT EXISTS playback_jobs (
  id           BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  company_id   BIGINT UNSIGNED NOT NULL,
  camera_id    BIGINT UNSIGNED NOT NULL,
  dvr_id       BIGINT UNSIGNED NOT NULL,
  stream_name  VARCHAR(140) NOT NULL,          -- e.g. site1_cam1_pb
  rtsp_url     VARCHAR(1000) NOT NULL,         -- recorder playback URL (has time range)
  start_at     DATETIME NOT NULL,              -- requested moment (site local)
  duration     INT UNSIGNED NOT NULL DEFAULT 300,
  status       ENUM('pending','running','done','error') NOT NULL DEFAULT 'pending',
  created_at   DATETIME NOT NULL,
  started_at   DATETIME DEFAULT NULL,
  PRIMARY KEY (id),
  KEY idx_poll (company_id, status, created_at),
  KEY idx_stream (company_id, stream_name, status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
