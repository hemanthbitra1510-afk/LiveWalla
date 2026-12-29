-- =====================================================================
--  NorisVue - complete database, every table the backend uses
--
--  For a NEW, EMPTY database (e.g. the one on the norisvue.com server).
--  It contains schema.sql and every migration_*.sql in one file, plus the
--  tables and columns the code uses that were never written down
--  (notifications, settings, rate_limits, status columns ...).
--
--  How to import:
--    cPanel -> phpMyAdmin -> click your database on the left
--           -> Import -> choose this file -> Go
--
--  Then put that database's name, user and password in backend/.env on
--  the same server (DB_NAME, DB_USER, DB_PASS). DB_HOST stays localhost.
--
--  Safe to import twice: nothing that already exists is touched.
--  MySQL 5.6+ / MariaDB 10.1+.
-- =====================================================================

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

-- ---------------------------------------------------------------------
--  companies - one row per customer
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS companies (
    id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    name        VARCHAR(150)    NOT NULL,
    enabled     TINYINT(1)      NOT NULL DEFAULT 1,
    created_at  TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
--  users - owner / manager / viewer, in one company
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    id             BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    company_id     BIGINT UNSIGNED NOT NULL,
    name           VARCHAR(120)    NOT NULL,
    email          VARCHAR(190)    NOT NULL,
    contact        VARCHAR(20)     NULL,
    password_hash  VARCHAR(255)    NOT NULL,
    role           ENUM('owner','manager','viewer') NOT NULL DEFAULT 'viewer',
    enabled        TINYINT(1)      NOT NULL DEFAULT 1,
    created_at     TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_users_email (email),
    KEY idx_users_company (company_id),
    CONSTRAINT fk_users_company FOREIGN KEY (company_id)
        REFERENCES companies (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
--  refresh_tokens - signed-in sessions (hashed, revocable)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS refresh_tokens (
    id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    user_id     BIGINT UNSIGNED NOT NULL,
    token_hash  CHAR(64)        NOT NULL,
    user_agent  VARCHAR(255)    NULL,
    ip_address  VARCHAR(64)     NULL,
    revoked     TINYINT(1)      NOT NULL DEFAULT 0,
    expires_at  DATETIME        NOT NULL,
    created_at  TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_rt_hash (token_hash),
    KEY idx_rt_user (user_id),
    CONSTRAINT fk_rt_user FOREIGN KEY (user_id)
        REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
--  pending_registrations - sign-ups waiting for email verification
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS pending_registrations (
    id             BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    company        VARCHAR(150)    NOT NULL,
    name           VARCHAR(120)    NOT NULL,
    email          VARCHAR(190)    NOT NULL,
    contact        VARCHAR(20)     NOT NULL DEFAULT '',
    password_hash  VARCHAR(255)    NOT NULL,
    token_hash     CHAR(64)        NOT NULL,
    expires_at     DATETIME        NOT NULL,
    created_at     TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_preg_email (email),
    UNIQUE KEY uq_preg_hash (token_hash)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
--  password_resets - "Forgot password?" links
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS password_resets (
    id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    user_id       BIGINT UNSIGNED NOT NULL,
    token_hash    CHAR(64)        NOT NULL,
    used          TINYINT(1)      NOT NULL DEFAULT 0,
    expires_at    DATETIME        NOT NULL,
    requested_ip  VARCHAR(64)     NULL,
    created_at    TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_pr_hash (token_hash),
    KEY idx_pr_user (user_id),
    CONSTRAINT fk_pr_user FOREIGN KEY (user_id)
        REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
--  dvrs - a site / recorder
--
--    local_ip      : where the site PC reaches the recorder (RTSP)
--    public_ip     : how viewers reach the site's HLS
--    http_port     : port serving HLS (8080 = site IIS, 8888 = VPS)
--    stream_host   : optional streaming server, e.g. stream.norisvue.com
--    nvr_*         : the recorder used for playback (blank = no playback)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS dvrs (
    id               BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    company_id       BIGINT UNSIGNED NOT NULL,
    name             VARCHAR(120)    NOT NULL,
    brand            ENUM('dahua','hikvision','cpplus','cpplus_new','uniview','secureye','generic')
                                     NOT NULL DEFAULT 'dahua',
    location         VARCHAR(120)    NOT NULL DEFAULT '',
    public_ip        VARCHAR(190)    NOT NULL DEFAULT '',
    local_ip         VARCHAR(64)     NOT NULL DEFAULT '',
    nvr_ip           VARCHAR(64)     NULL DEFAULT NULL,
    nvr_port         INT             NULL DEFAULT 554,
    nvr_user         VARCHAR(64)     NULL DEFAULT NULL,
    nvr_pass_enc     TEXT            NULL,
    nvr_brand        VARCHAR(32)     NULL DEFAULT NULL,
    rtsp_port        INT             NOT NULL DEFAULT 554,
    http_port        INT             NOT NULL DEFAULT 8080,
    site_scheme      ENUM('http','https') NOT NULL DEFAULT 'http',
    stream_host      VARCHAR(190)    NOT NULL DEFAULT '',
    stream_port      INT             NOT NULL DEFAULT 8888,
    stream_scheme    ENUM('http','https') NOT NULL DEFAULT 'https',
    username         VARCHAR(64)     NOT NULL DEFAULT 'admin',
    password_enc     TEXT            NULL,
    channels         INT             NOT NULL DEFAULT 8,
    notes            TEXT            NULL,
    enabled          TINYINT(1)      NOT NULL DEFAULT 1,
    status           ENUM('unknown','online','offline') NOT NULL DEFAULT 'unknown',
    last_checked_at  DATETIME        NULL DEFAULT NULL,
    created_at       TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY idx_dvrs_company (company_id),
    KEY idx_dvrs_location (company_id, location),
    CONSTRAINT fk_dvrs_company FOREIGN KEY (company_id)
        REFERENCES companies (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
--  cameras
--
--  stream_name == the folder the site PC writes HLS into == the URL path.
--  Within one company: names, stream names and IP addresses don't repeat
--  (a blank IP may repeat: cameras behind an NVR have none of their own).
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS cameras (
    id               BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    company_id       BIGINT UNSIGNED NOT NULL,
    dvr_id           BIGINT UNSIGNED NOT NULL,
    camera_ip        VARCHAR(64)     NULL,
    name             VARCHAR(120)    NOT NULL,
    channel_no       INT             NOT NULL DEFAULT 1,
    stream_type      ENUM('main','sub') NOT NULL DEFAULT 'main',
    stream_name      VARCHAR(120)    NOT NULL,
    rtsp_url         VARCHAR(500)    NULL,
    location         VARCHAR(120)    NULL,
    enabled          TINYINT(1)      NOT NULL DEFAULT 1,
    status           ENUM('unknown','online','offline') NOT NULL DEFAULT 'unknown',
    last_checked_at  DATETIME        NULL DEFAULT NULL,
    created_at       TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_cameras_company_stream (company_id, stream_name),
    UNIQUE KEY uq_cameras_company_name (company_id, name),
    UNIQUE KEY uq_cameras_company_ip (company_id, camera_ip),
    KEY idx_cameras_company (company_id),
    KEY idx_cameras_dvr (dvr_id),
    CONSTRAINT fk_cameras_company FOREIGN KEY (company_id)
        REFERENCES companies (id) ON DELETE CASCADE,
    CONSTRAINT fk_cameras_dvr FOREIGN KEY (dvr_id)
        REFERENCES dvrs (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
--  playback_jobs - footage requests waiting for the site PC
--  (the columns of both playback designs, so either code path works)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS playback_jobs (
    id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    company_id    BIGINT UNSIGNED NOT NULL,
    camera_id     BIGINT UNSIGNED NOT NULL,
    dvr_id        BIGINT UNSIGNED NULL DEFAULT NULL,
    stream_name   VARCHAR(140)    NOT NULL,
    rtsp_url      VARCHAR(1000)   NULL DEFAULT NULL,
    start_at      DATETIME        NULL DEFAULT NULL,
    duration      INT UNSIGNED    NOT NULL DEFAULT 300,
    start_time    DATETIME        NULL DEFAULT NULL,
    end_time      DATETIME        NULL DEFAULT NULL,
    status        ENUM('pending','running','ready','error','done') NOT NULL DEFAULT 'pending',
    hls_url       VARCHAR(400)    NULL DEFAULT NULL,
    message       VARCHAR(300)    NULL DEFAULT NULL,
    requested_by  BIGINT UNSIGNED NULL DEFAULT NULL,
    created_at    TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    started_at    DATETIME        NULL DEFAULT NULL,
    updated_at    TIMESTAMP       NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY idx_poll (company_id, status, created_at),
    KEY idx_stream (company_id, stream_name, status),
    KEY idx_camera (camera_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
--  camera_recordings - what each site PC has recorded, per camera,
--  reported by NorisVue every minute for the Playback timeline.
--  spans/oldest_at/newest_at: the site PC's clock. reported_at: this
--  database's clock.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS camera_recordings (
    camera_id    BIGINT UNSIGNED NOT NULL,
    company_id   BIGINT UNSIGNED NOT NULL,
    keep_days    INT UNSIGNED    NOT NULL DEFAULT 0,
    oldest_at    DATETIME        NULL DEFAULT NULL,
    newest_at    DATETIME        NULL DEFAULT NULL,
    spans        MEDIUMTEXT      NULL,
    files        INT UNSIGNED    NOT NULL DEFAULT 0,
    bytes        BIGINT UNSIGNED NOT NULL DEFAULT 0,
    recording    TINYINT(1)      NOT NULL DEFAULT 0,
    reported_at  DATETIME        NOT NULL,
    PRIMARY KEY (camera_id),
    KEY idx_recordings_company (company_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
--  event_logs - audit trail
--  (entity/ip and entity_type/ip_address: the two loggers in the code)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS event_logs (
    id           BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    company_id   BIGINT UNSIGNED NULL,
    user_id      BIGINT UNSIGNED NULL,
    action       VARCHAR(60)     NOT NULL,
    entity       VARCHAR(40)     NOT NULL DEFAULT '',
    entity_type  VARCHAR(40)     NULL DEFAULT NULL,
    entity_id    BIGINT UNSIGNED NULL,
    detail       VARCHAR(255)    NULL,
    ip           VARCHAR(64)     NULL,
    ip_address   VARCHAR(64)     NULL,
    created_at   TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY idx_logs_company (company_id, id),
    CONSTRAINT fk_logs_company FOREIGN KEY (company_id)
        REFERENCES companies (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
--  notifications - e.g. "DVR offline"
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS notifications (
    id           BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    company_id   BIGINT UNSIGNED NOT NULL,
    type         VARCHAR(40)     NOT NULL,
    severity     VARCHAR(16)     NOT NULL DEFAULT 'info',
    title        VARCHAR(190)    NOT NULL,
    message      TEXT            NULL,
    entity_type  VARCHAR(40)     NULL,
    entity_id    BIGINT UNSIGNED NULL,
    is_read      TINYINT(1)      NOT NULL DEFAULT 0,
    created_at   TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY idx_notes_company (company_id, created_at),
    CONSTRAINT fk_notes_company FOREIGN KEY (company_id)
        REFERENCES companies (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
--  settings - per-company key/value settings
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS settings (
    id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    company_id  BIGINT UNSIGNED NOT NULL,
    skey        VARCHAR(80)     NOT NULL,
    svalue      TEXT            NULL,
    updated_at  TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_settings_key (company_id, skey),
    CONSTRAINT fk_settings_company FOREIGN KEY (company_id)
        REFERENCES companies (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
--  rate_limits - slows down repeated sign-in attempts
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS rate_limits (
    id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    rl_key        VARCHAR(190)    NOT NULL,
    hits          INT UNSIGNED    NOT NULL DEFAULT 0,
    window_start  TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_rl_key (rl_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

SET FOREIGN_KEY_CHECKS = 1;

-- ---------------------------------------------------------------------
--  Last step: a camera always takes its company from its DVR.
--  Some shared hosts don't allow triggers. If phpMyAdmin shows an error
--  here, ignore it: every table above is already created, and the app
--  sets the company itself.
-- ---------------------------------------------------------------------
DROP TRIGGER IF EXISTS trg_cameras_before_insert;
DELIMITER //
CREATE TRIGGER trg_cameras_before_insert
BEFORE INSERT ON cameras
FOR EACH ROW
BEGIN
    DECLARE v_company BIGINT UNSIGNED;
    SELECT company_id INTO v_company FROM dvrs WHERE id = NEW.dvr_id;
    IF v_company IS NOT NULL THEN
        SET NEW.company_id = v_company;
    END IF;
END//
DELIMITER ;

-- =====================================================================
--  Done. 12 tables. Open the website and use "Create account" to make
--  the first owner account.
-- =====================================================================
