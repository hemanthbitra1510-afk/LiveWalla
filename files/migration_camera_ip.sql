-- =====================================================================
--  NORIS CCTV — cameras get their own IP address
--
--  Why: a site can hold many cameras. Previously a camera was identified
--  by (recorder + channel), which works for cameras behind an NVR but not
--  for direct IP cameras — each of those has its own address.
--
--  After this migration, within one company:
--    * a camera NAME may not repeat
--    * a camera IP may not repeat  (blank/NULL is allowed many times,
--      for cameras that sit behind an NVR channel instead)
--    * the same channel number MAY repeat, because direct IP cameras
--      are all "channel 1" on their own device
--
--  Run once. Safe to re-run: each step is guarded.
-- =====================================================================

-- ---------------------------------------------------------------------
-- 1. Add the column (skip silently if it already exists)
-- ---------------------------------------------------------------------
SET @exists := (
    SELECT COUNT(*) FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME   = 'cameras'
      AND COLUMN_NAME  = 'camera_ip'
);
SET @sql := IF(@exists = 0,
    'ALTER TABLE cameras ADD COLUMN camera_ip VARCHAR(64) NULL AFTER dvr_id',
    'SELECT "camera_ip already present" AS note');
PREPARE s FROM @sql; EXECUTE s; DEALLOCATE PREPARE s;

-- ---------------------------------------------------------------------
-- 2. Drop the old channel-based unique key.
--    It blocked a second direct IP camera on the same site, because both
--    are channel 1.
-- ---------------------------------------------------------------------
SET @exists := (
    SELECT COUNT(*) FROM information_schema.STATISTICS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME   = 'cameras'
      AND INDEX_NAME   = 'uq_cameras_channel'
);
SET @sql := IF(@exists > 0,
    'ALTER TABLE cameras DROP INDEX uq_cameras_channel',
    'SELECT "uq_cameras_channel already removed" AS note');
PREPARE s FROM @sql; EXECUTE s; DEALLOCATE PREPARE s;

-- ---------------------------------------------------------------------
-- 3. Camera names unique within a company
--
--    If this fails, you already have two cameras sharing a name.
--    Find them with:
--      SELECT company_id, name, COUNT(*) c FROM cameras
--      GROUP BY company_id, name HAVING c > 1;
--    Rename one, then re-run.
-- ---------------------------------------------------------------------
SET @exists := (
    SELECT COUNT(*) FROM information_schema.STATISTICS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME   = 'cameras'
      AND INDEX_NAME   = 'uq_cameras_company_name'
);
SET @sql := IF(@exists = 0,
    'ALTER TABLE cameras ADD UNIQUE KEY uq_cameras_company_name (company_id, name)',
    'SELECT "uq_cameras_company_name already present" AS note');
PREPARE s FROM @sql; EXECUTE s; DEALLOCATE PREPARE s;

-- ---------------------------------------------------------------------
-- 4. Camera IPs unique within a company
--
--    MySQL allows repeated NULLs in a unique index, so cameras behind an
--    NVR (which have no address of their own) are unaffected.
-- ---------------------------------------------------------------------
SET @exists := (
    SELECT COUNT(*) FROM information_schema.STATISTICS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME   = 'cameras'
      AND INDEX_NAME   = 'uq_cameras_company_ip'
);
SET @sql := IF(@exists = 0,
    'ALTER TABLE cameras ADD UNIQUE KEY uq_cameras_company_ip (company_id, camera_ip)',
    'SELECT "uq_cameras_company_ip already present" AS note');
PREPARE s FROM @sql; EXECUTE s; DEALLOCATE PREPARE s;

-- ---------------------------------------------------------------------
--  Done. Check the result with:
--     SHOW INDEX FROM cameras;
-- ---------------------------------------------------------------------
