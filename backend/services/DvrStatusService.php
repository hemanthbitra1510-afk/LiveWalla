<?php
declare(strict_types=1);

namespace App\Services;

/**
 * Lightweight reachability check. A full RTSP DESCRIBE handshake would be
 * ideal but a TCP connect to the RTSP port is a fast, dependency-free proxy
 * for "is this DVR alive?" and is safe to run from PHP-FPM.
 */
final class DvrStatusService
{
    /** @return array{online:bool, latency_ms:?int, message:string} */
    public static function test(string $host, int $port, float $timeout = 3.0): array
    {
        if ($host === '' || $port <= 0) {
            return ['online' => false, 'latency_ms' => null, 'message' => 'Missing host or port'];
        }

        $start = microtime(true);
        $errno = 0;
        $errstr = '';
        $conn = @fsockopen($host, $port, $errno, $errstr, $timeout);
        if ($conn === false) {
            return [
                'online'     => false,
                'latency_ms' => null,
                'message'    => $errstr !== '' ? $errstr : 'Connection refused / timed out',
            ];
        }
        $latency = (int) round((microtime(true) - $start) * 1000);
        fclose($conn);

        return ['online' => true, 'latency_ms' => $latency, 'message' => 'Reachable'];
    }
}
