-- =====================================================================
--  NorisVue - email verification for new accounts + password reset links
--
--  Run once on the live database BEFORE uploading the new backend:
--    cPanel -> phpMyAdmin -> your database -> Import -> this file -> Go
--
--  Only adds tables and a contact number column. Existing accounts keep
--  signing in as before. Safe to run twice, also if an earlier copy of this
--  file was already imported.
-- =====================================================================

-- Sign-ups waiting for the emailed link to be opened.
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

-- Contact number, added only where it is missing.
SET @sql = IF((SELECT COUNT(*) FROM information_schema.COLUMNS
               WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'users' AND COLUMN_NAME = 'contact') = 0,
              'ALTER TABLE users ADD COLUMN contact VARCHAR(20) NULL AFTER email', 'DO 0');
PREPARE st FROM @sql; EXECUTE st; DEALLOCATE PREPARE st;

SET @sql = IF((SELECT COUNT(*) FROM information_schema.COLUMNS
               WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'pending_registrations' AND COLUMN_NAME = 'contact') = 0,
              'ALTER TABLE pending_registrations ADD COLUMN contact VARCHAR(20) NOT NULL DEFAULT '''' AFTER email', 'DO 0');
PREPARE st FROM @sql; EXECUTE st; DEALLOCATE PREPARE st;

-- "Forgot password?" links (skipped if the table is already there).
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

-- Limits how often one address can ask for emails.
CREATE TABLE IF NOT EXISTS rate_limits (
    id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    rl_key        VARCHAR(190)    NOT NULL,
    hits          INT UNSIGNED    NOT NULL DEFAULT 0,
    window_start  TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_rl_key (rl_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
