-- ============================================================
--  NorisVue - what each site PC has recorded, for Playback
--
--  NorisVue on the site PC records each camera to its own disk,
--  keeping the days chosen (1 day = a rolling 24 hours). Every
--  minute it reports here which times it holds for each camera,
--  so the website's Playback page can show them on its timeline.
--  One row per camera, replaced by each report.
--
--  Times in `spans`, `oldest_at` and `newest_at` are the site PC's
--  own clock, as the Playback page asks for them. `reported_at` is
--  this database's clock, so how long ago a PC last reported is
--  always worked out on one clock.
--
--  Run once in phpMyAdmin -> your database -> SQL. Safe to run twice.
--  MySQL 5.6+ / MariaDB 10.1+.
-- ============================================================

CREATE TABLE IF NOT EXISTS camera_recordings (
  camera_id    BIGINT UNSIGNED NOT NULL,
  company_id   BIGINT UNSIGNED NOT NULL,
  keep_days    INT UNSIGNED    NOT NULL DEFAULT 0,   -- 0 = not recorded on the PC
  oldest_at    DATETIME        NULL DEFAULT NULL,    -- first moment kept
  newest_at    DATETIME        NULL DEFAULT NULL,    -- last moment on disk
  spans        MEDIUMTEXT      NULL,                 -- JSON [["Y-m-d H:i:s","Y-m-d H:i:s"], ...]
  files        INT UNSIGNED    NOT NULL DEFAULT 0,
  bytes        BIGINT UNSIGNED NOT NULL DEFAULT 0,
  recording    TINYINT(1)      NOT NULL DEFAULT 0,   -- writing right now
  reported_at  DATETIME        NOT NULL,
  PRIMARY KEY (camera_id),
  KEY idx_recordings_company (company_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
