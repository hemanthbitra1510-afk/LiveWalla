<?php
declare(strict_types=1);

namespace App\Services;

/** Builds the per-brand LIVE RTSP URL used by the site relay. */
final class RtspUrlBuilder
{
    /**
     * $cameraIp, when given, is the camera's own address and wins over the
     * recorder's. Direct IP cameras each have one; cameras behind an NVR
     * leave it blank and are reached through the recorder by channel.
     */
    public static function build(array $dvr, int $channel, string $stream, string $password, ?string $cameraIp = null): string
    {
        $host = ($cameraIp !== null && trim($cameraIp) !== '')
            ? trim($cameraIp)
            : ($dvr['local_ip'] ?: ($dvr['public_ip'] ?: '0.0.0.0'));
        $port = (int) ($dvr['rtsp_port'] ?? 554);
        $user = rawurlencode((string) ($dvr['username'] ?? 'admin'));
        $pass = rawurlencode($password);
        $base = "rtsp://{$user}:{$pass}@{$host}:{$port}";

        $subtype   = $stream === 'sub' ? 1 : 0;
        $hikStream = $stream === 'sub' ? '02' : '01';

        return match ($dvr['brand'] ?? 'generic') {
            'hikvision' => "{$base}/Streaming/Channels/{$channel}{$hikStream}",
            'uniview'   => "{$base}/media/video{$channel}",
            // Newer CP Plus firmware: /cam/realmonitor answers 404 there.
            'cpplus_new' => "{$base}/video/live?channel={$channel}&subtype={$subtype}",
            'generic'   => "{$base}/stream" . ($subtype + 1),
            default     => "{$base}/cam/realmonitor?channel={$channel}&subtype={$subtype}",
        };
    }

    /** Password replaced with asterisks — safe to return to the UI. */
    public static function buildMasked(array $dvr, int $channel, string $stream, ?string $cameraIp = null): string
    {
        return self::build($dvr, $channel, $stream, '******', $cameraIp);
    }
}
