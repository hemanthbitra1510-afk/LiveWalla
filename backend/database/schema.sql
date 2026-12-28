-- =====================================================================
--  NORIS CCTV — database schema
--  Import once into your database (e.g. norissolutions_cctv).
--  MySQL 5.7+ / MariaDB 10.2+
-- =====================================================================

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

-- ---------------------------------------------------------------------
--  companies — one row per customer (multi-tenant boundary)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS companies (
    id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    name        VARCHAR(150)    NOT NULL,
    enabled     TINYINT(1)      NOT NULL DEFAULT 1,
    created_at  TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ---------------------------------------------------------------------
--  users — owner / manager / viewer, scoped to a company
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    id             BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    company_id     BIGINT UNSIGNED NOT NULL,
    name           VARCHAR(120)    NOT NULL,
    email          VARCHAR(190)    NOT NULL,
    password_hash  VARCHAR(255)    NOT NULL,
    role           ENUM('owner','manager','viewer') NOT NULL DEFAULT 'viewer',
    enabled        TINYINT(1)      NOT NULL DEFAULT 1,
    created_at     TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_users_email (email),
    KEY idx_users_company (company_id),
    CONSTRAINT fk_users_company FOREIGN KEY (company_id)
        REFERENCES companies (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ---------------------------------------------------------------------
--  refresh_tokens — long-lived sessions (hashed, revocable)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS refresh_tokens (
    id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    user_id     BIGINT UNSIGNED NOT NULL,
    token_hash  CHAR(64)        NOT NULL,
    revoked     TINYINT(1)      NOT NULL DEFAULT 0,
    expires_at  DATETIME        NOT NULL,
    created_at  TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_rt_hash (token_hash),
    KEY idx_rt_user (user_id),
    CONSTRAINT fk_rt_user FOREIGN KEY (user_id)
        REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ---------------------------------------------------------------------
--  dvrs — a recorder OR a site delivery point
--
--    local_ip    : where the site PC reaches the device (RTSP source)
--    public_ip    : how VIEWERS reach the site's HLS (public IP / DDNS / VPS host)
--    http_port   : port serving HLS  (8080 = site IIS, 8888 = VPS)
--    site_scheme : http for IIS on a LAN/public IP, https for the VPS
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS dvrs (
    id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    company_id    BIGINT UNSIGNED NOT NULL,
    name          VARCHAR(120)    NOT NULL,
    brand         ENUM('dahua','hikvision','cpplus','cpplus_new','uniview','secureye','generic')
                                  NOT NULL DEFAULT 'dahua',
    location      VARCHAR(120)    NOT NULL DEFAULT '',
    public_ip     VARCHAR(190)    NOT NULL DEFAULT '',
    local_ip      VARCHAR(64)     NOT NULL DEFAULT '',
    rtsp_port     INT             NOT NULL DEFAULT 554,
    http_port     INT             NOT NULL DEFAULT 8080,
    site_scheme   ENUM('http','https') NOT NULL DEFAULT 'http',
    username      VARCHAR(64)     NOT NULL DEFAULT 'admin',
    password_enc  TEXT            NULL,
    channels      INT             NOT NULL DEFAULT 8,
    notes         TEXT            NULL,
    enabled       TINYINT(1)      NOT NULL DEFAULT 1,
    created_at    TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY idx_dvrs_company (company_id),
    KEY idx_dvrs_location (company_id, location),
    CONSTRAINT fk_dvrs_company FOREIGN KEY (company_id)
        REFERENCES companies (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ---------------------------------------------------------------------
--  cameras
--
--  GOLDEN RULE: stream_name == the folder the site PC writes HLS into
--               == the URL path segment.
--  stream_name is unique PER COMPANY, so two customers may both use "cam1".
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS cameras (
    id           BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    company_id   BIGINT UNSIGNED NOT NULL,
    dvr_id       BIGINT UNSIGNED NOT NULL,
    camera_ip    VARCHAR(64)     NULL,
    name         VARCHAR(120)    NOT NULL,
    channel_no   INT             NOT NULL DEFAULT 1,
    stream_type  ENUM('main','sub') NOT NULL DEFAULT 'main',
    stream_name  VARCHAR(120)    NOT NULL,
    rtsp_url     VARCHAR(500)    NULL,
    location     VARCHAR(120)    NULL,
    enabled      TINYINT(1)      NOT NULL DEFAULT 1,
    created_at   TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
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
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ---------------------------------------------------------------------
--  event_logs — audit trail
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS event_logs (
    id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    company_id  BIGINT UNSIGNED NOT NULL,
    user_id     BIGINT UNSIGNED NULL,
    action      VARCHAR(60)     NOT NULL,
    entity      VARCHAR(40)     NOT NULL,
    entity_id   BIGINT UNSIGNED NULL,
    detail      VARCHAR(255)    NULL,
    ip          VARCHAR(64)     NULL,
    created_at  TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY idx_logs_company (company_id, id),
    CONSTRAINT fk_logs_company FOREIGN KEY (company_id)
        REFERENCES companies (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ---------------------------------------------------------------------
--  Keep company_id on cameras consistent with its DVR automatically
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

SET FOREIGN_KEY_CHECKS = 1;

-- =====================================================================
--  OPTIONAL demo account — delete these two lines for a clean install.
--  Sign-in:  demo@noris.local  /  demo1234
-- =====================================================================
-- INSERT INTO companies (name) VALUES ('Demo Company');
-- INSERT INTO users (company_id, name, email, password_hash, role)
-- VALUES (LAST_INSERT_ID(), 'Demo Owner', 'demo@noris.local',
--         '$2y$10$e0NR9m1u3Yx8Qq2K7pXQ9uJ4vHhVJ8kZ3nB1cD5fG7hI9jK1lM3nO', 'owner');
