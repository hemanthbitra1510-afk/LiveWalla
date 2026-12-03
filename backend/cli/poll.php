<?php
declare(strict_types=1);

/**
 * Cron worker. Run every minute:
 *   * * * * * php /path/to/backend/cli/poll.php >> /path/to/backend/logs/cron.log 2>&1
 *
 * - Re-syncs the MediaMTX config (self-healing if it drifts).
 * - Probes every enabled DVR and updates online/offline status.
 * - Cascades DVR offline status to its cameras and raises notifications.
 */

require __DIR__ . '/../config/autoload.php';
$config = require __DIR__ . '/../config/config.php';

use App\Config\Database;
use App\Services\DvrStatusService;
use App\Services\MediaMtxService;

Database::connect($config['db']);
$pdo = Database::pdo();

// 1) Rebuild MediaMTX config from the current camera set.
(new MediaMtxService($config['mediamtx'], $config['crypto']['key']))->sync();

// 2) Probe DVRs.
$dvrs = $pdo->query('SELECT * FROM dvrs WHERE enabled = 1')->fetchAll();
foreach ($dvrs as $dvr) {
    $host = $dvr['public_ip'] ?: $dvr['local_ip'] ?: '';
    $res  = DvrStatusService::test($host, (int) $dvr['rtsp_port'], 4.0);
    $status = $res['online'] ? 'online' : 'offline';

    $pdo->prepare('UPDATE dvrs SET status = ?, last_checked_at = CURRENT_TIMESTAMP WHERE id = ?')
        ->execute([$status, $dvr['id']]);

    // Cascade to cameras (the AFTER UPDATE trigger raises offline notifications).
    $pdo->prepare('UPDATE cameras SET status = ?, last_checked_at = CURRENT_TIMESTAMP WHERE dvr_id = ?')
        ->execute([$status, $dvr['id']]);

    if (!$res['online']) {
        $pdo->prepare(
            'INSERT INTO notifications (company_id, type, severity, title, message, entity_type, entity_id)
             VALUES (?, "dvr_offline", "critical", ?, ?, "dvr", ?)'
        )->execute([
            $dvr['company_id'],
            'DVR offline: ' . $dvr['name'],
            $res['message'],
            $dvr['id'],
        ]);
    }

    echo sprintf("[%s] DVR #%d %-20s -> %s\n",
        date('H:i:s'), $dvr['id'], $dvr['name'], strtoupper($status));
}

echo "Done.\n";
