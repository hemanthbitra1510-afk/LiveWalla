<?php
declare(strict_types=1);

namespace App\Services;

/**
 * Builds the browser-playable HLS URL for a camera.
 *
 *   {scheme}://{host}:{port}/{stream_name}/index.m3u8
 *
 * The host is the site's public IP/DDNS (or the local IP when viewing on-site).
 * Default ports (80 for http, 443 for https) are omitted from the URL.
 */
final class StreamUrl
{
    public static function safeName(string $name): string
    {
        $n = preg_replace('/[^A-Za-z0-9_\-]/', '', $name) ?? '';
        return $n === '' ? 'stream' : $n;
    }

    /**
     * @param array $cam      camera row (joined with its dvr)
     * @param array $default  global stream server from config['stream']
     */
    public static function hls(array $cam, array $default = []): ?string
    {
        $name = self::safeName((string) ($cam['stream_name'] ?? ''));
        if ($name === 'stream' && ($cam['stream_name'] ?? '') === '') {
            return null;
        }

        // Preferred: a streaming server (VPS) the site pushes to, reachable
        // from anywhere. Priority: this DVR's own stream_host, else the global
        // default from config. Falls back to the site's own IP if neither set.
        $streamHost   = trim((string) ($cam['stream_host'] ?? ''));
        $usingDefault = false;
        if ($streamHost === '' && !empty($default['host'])) {
            $streamHost   = trim((string) $default['host']);
            $usingDefault = true;
        }
        if ($streamHost !== '') {
            if ($usingDefault) {
                $scheme = ($default['scheme'] ?? 'https') === 'http' ? 'http' : 'https';
                $port   = (int) ($default['port'] ?? 8888);
            } else {
                $scheme = ($cam['stream_scheme'] ?? 'https') === 'http' ? 'http' : 'https';
                $port   = (int) ($cam['stream_port'] ?? 8888);
            }
            return self::compose($scheme, $streamHost, $port, $name);
        }

        // Fallback: serve from the site's own address (original behaviour).
        $host = ($cam['public_ip'] ?? '') ?: ($cam['local_ip'] ?? '');
        if ($host === '' || $host === null) {
            return null;
        }
        $scheme = ($cam['site_scheme'] ?? 'http') === 'https' ? 'https' : 'http';
        $port   = (int) ($cam['http_port'] ?? 8080);

        return self::compose($scheme, $host, $port, $name);
    }

    /** {scheme}://{host}[:{port}]/{name}/index.m3u8, dropping default ports. */
    private static function compose(string $scheme, string $host, int $port, string $name): string
    {
        $isDefault = ($scheme === 'http' && $port === 80) || ($scheme === 'https' && $port === 443);
        $hostPart  = $isDefault ? $host : "{$host}:{$port}";
        return "{$scheme}://{$hostPart}/{$name}/index.m3u8";
    }

    /** The Windows folder the site PC must write into (matches stream_name). */
    public static function folder(array $cam): string
    {
        return self::safeName((string) ($cam['stream_name'] ?? ''));
    }
}
