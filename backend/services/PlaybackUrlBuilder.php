<?php
declare(strict_types=1);

namespace App\Services;

/**
 * Builds the per-brand PLAYBACK RTSP URL — the same idea as RtspUrlBuilder,
 * but seeking to a specific time instead of the live edge.
 *
 * The recorder streams this footage from ITS OWN disk over RTSP. The site
 * relay pulls it and re-serves it as HLS exactly like live — nothing is
 * stored on the PC.
 *
 * Time-seek works on recorders that support it (Dahua, CP Plus, Hikvision,
 * Uniview). A recorder that ignores the requested time will play live; that
 * is a firmware limitation, not something this builder can change.
 */
final class PlaybackUrlBuilder
{
    /**
     * @param array       $dvr        recorder row
     * @param int         $channel    camera channel on the recorder
     * @param string      $stream     'main' | 'sub'
     * @param string      $startLocal 'Y-m-d H:i:s' in the site's local time
     * @param int         $durationSec window length (min 30s)
     * @param string      $password   plaintext (caller decrypts)
     * @param string|null $cameraIp   camera's own IP, if it has one
     */
    public static function build(
        array $dvr,
        int $channel,
        string $stream,
        string $startLocal,
        int $durationSec,
        string $password,
        ?string $cameraIp = null
    ): string {
        $host = ($cameraIp !== null && trim($cameraIp) !== '')
            ? trim($cameraIp)
            : ($dvr['local_ip'] ?: ($dvr['public_ip'] ?: '0.0.0.0'));
        $port = (int) ($dvr['rtsp_port'] ?? 554);
        $user = rawurlencode((string) ($dvr['username'] ?? 'admin'));
        $pass = rawurlencode($password);
        $base = "rtsp://{$user}:{$pass}@{$host}:{$port}";

        $startTs = strtotime($startLocal) ?: time();
        $endTs   = $startTs + max(30, $durationSec);

        $subtype   = $stream === 'sub' ? 1 : 0;
        $hikStream = $stream === 'sub' ? '02' : '01';

        return match ($dvr['brand'] ?? 'generic') {
            // Hikvision: UTC ISO 8601 start/end on the playback track.
            'hikvision' => sprintf(
                '%s/Streaming/tracks/%d%s?starttime=%s&endtime=%s',
                $base, $channel, $hikStream,
                gmdate('Ymd\THis\Z', $startTs),
                gmdate('Ymd\THis\Z', $endTs)
            ),
            // Newer CP Plus cameras keep no footage of their own (no ONVIF
            // replay service), so there is no recorder to ask: an empty URL
            // tells the site PC to play from its own recordings instead.
            'cpplus_new' => '',
            // Uniview shares the Dahua-style playback path.
            'uniview' => sprintf(
                '%s/cam/playback?channel=%d&subtype=%d&starttime=%s&endtime=%s',
                $base, $channel, $subtype,
                urlencode(date('Y-m-d H:i:s', $startTs)),
                urlencode(date('Y-m-d H:i:s', $endTs))
            ),
            // Dahua / CP Plus / generic default: playback with start/end time.
            default => sprintf(
                '%s/cam/playback?channel=%d&subtype=%d&starttime=%s&endtime=%s',
                $base, $channel, $subtype,
                urlencode(date('Y-m-d H:i:s', $startTs)),
                urlencode(date('Y-m-d H:i:s', $endTs))
            ),
        };
    }

    /** Password masked — safe to show in the UI / logs. */
    public static function buildMasked(
        array $dvr,
        int $channel,
        string $stream,
        string $startLocal,
        int $durationSec,
        ?string $cameraIp = null
    ): string {
        return self::build($dvr, $channel, $stream, $startLocal, $durationSec, '******', $cameraIp);
    }
}
