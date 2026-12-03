-- ============================================================
-- Playback job queue: the app enqueues a request; the site PC
-- agent claims it, relays the NVR recording, and reports the URL.
-- ============================================================
CREATE TABLE IF NOT EXISTS playback_jobs (
  id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  company_id    BIGINT UNSIGNED NOT NULL,
  camera_id     BIGINT UNSIGNED NOT NULL,
  stream_name   VARCHAR(120) NOT NULL,        -- <stream>_playback target
  start_time    DATETIME NOT NULL,
  end_time      DATETIME NOT NULL,
  status        ENUM('pending','running','ready','error','done') NOT NULL DEFAULT 'pending',
  hls_url       VARCHAR(400) DEFAULT NULL,
  message       VARCHAR(300) DEFAULT NULL,
  requested_by  BIGINT UNSIGNED DEFAULT NULL,
  created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_company_status (company_id, status),
  KEY idx_camera (camera_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
