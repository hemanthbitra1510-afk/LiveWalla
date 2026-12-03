<?php
declare(strict_types=1);

namespace App\Middleware;

use App\Config\Database;
use App\Helpers\Response;

final class RateLimit
{
    public static function check(string $route, int $max, int $window): void
    {
        $ip  = $_SERVER['REMOTE_ADDR'] ?? '0.0.0.0';
        $key = substr($ip . '|' . $route, 0, 190);
        $pdo = Database::pdo();

        $pdo->beginTransaction();
        try {
            $stmt = $pdo->prepare(
                'SELECT id, hits, UNIX_TIMESTAMP(window_start) AS ws
                 FROM rate_limits WHERE rl_key = ? FOR UPDATE'
            );
            $stmt->execute([$key]);
            $row = $stmt->fetch();
            $now = time();

            if (!$row) {
                $pdo->prepare('INSERT INTO rate_limits (rl_key, hits) VALUES (?, 1)')
                    ->execute([$key]);
            } elseif (($now - (int) $row['ws']) >= $window) {
                $pdo->prepare(
                    'UPDATE rate_limits SET hits = 1, window_start = CURRENT_TIMESTAMP WHERE id = ?'
                )->execute([$row['id']]);
            } elseif ((int) $row['hits'] >= $max) {
                $pdo->commit();
                header('Retry-After: ' . ($window - ($now - (int) $row['ws'])));
                Response::error('Too many requests. Slow down.', 429);
            } else {
                $pdo->prepare('UPDATE rate_limits SET hits = hits + 1 WHERE id = ?')
                    ->execute([$row['id']]);
            }
            $pdo->commit();
        } catch (\Throwable $e) {
            if ($pdo->inTransaction()) {
                $pdo->rollBack();
            }
            // Fail open — never block traffic because the limiter errored.
        }
    }
}
