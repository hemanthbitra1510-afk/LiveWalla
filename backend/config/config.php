<?php

declare(strict_types=1);

/**
 * Central configuration.
 *
 * Values are read from environment variables when present (recommended in
 * production via Apache SetEnv / .env loader) and fall back to the defaults
 * below for local development.
 */

// --- Load a .env file if one exists (very small parser, no dependency) ---
$envFile = dirname(__DIR__) . '/.env';
if (is_readable($envFile)) {
    foreach (file($envFile, FILE_IGNORE_NEW_LINES | FILE_SKIP_EMPTY_LINES) as $line) {
        if (str_starts_with(trim($line), '#')) {
            continue;
        }
        [$k, $v] = array_pad(explode('=', $line, 2), 2, '');
        $k = trim($k);
        $v = trim($v, " \t\"'");
        if ($k !== '' && getenv($k) === false) {
            putenv("$k=$v");
            $_ENV[$k] = $v;
        }
    }
}

function env(string $key, mixed $default = null): mixed
{
    $val = getenv($key);
    return $val === false ? $default : $val;
}

/**
 * Required secret: read from the environment / .env, never hardcoded.
 * Fails fast if it is missing, so a misconfigured deploy can't silently
 * run with an empty key.
 */
function env_required(string $key): string
{
    $val = getenv($key);
    if ($val === false || $val === '') {
        http_response_code(500);
        exit("Configuration error: {$key} is not set. Add it to backend/.env");
    }
    return (string) $val;
}

return [
    'app' => [
        'name'   => 'NORIS CCTV',
        'env'    => env('APP_ENV', 'production'),
        'debug'  => filter_var(env('APP_DEBUG', 'false'), FILTER_VALIDATE_BOOL),
        // Comma separated list of allowed origins for CORS.
        'cors_origins' => env('CORS_ORIGINS', 'https://cctv.norissolutions.com,http://localhost:5173'),
    ],

    'db' => [
        'host'    => env('DB_HOST', 'localhost'),
        'port'    => (int) env('DB_PORT', '3306'),
        'name'    => env('DB_NAME', 'norissolutions_cctv'),
        'user'    => env('DB_USER', 'norissolutions_NorisQCS'),
        'pass'    => env_required('Susmitha.1234%'),
        'charset' => 'utf8mb4',
    ],

    'jwt' => [
        // 256-bit secret. MUST be overridden in production.
        'secret'         => env_required('JWT_SECRET'),
        'issuer'         => env('JWT_ISSUER', 'noris-cctv'),
        'access_ttl'     => (int) env('JWT_ACCESS_TTL', '900'),      // 15 min
        'refresh_ttl'    => (int) env('JWT_REFRESH_TTL', '1209600'), // 14 days
        'algo'           => 'HS256',
    ],

    // 32-byte key (hex or raw) used to encrypt DVR passwords at rest.
    'crypto' => [
        'key' => env_required('CRYPTO_KEY'),
    ],

    // -----------------------------------------------------------------
    //  Default streaming server (VPS) for remote preview.
    //  Set once and every camera previews through the VPS automatically,
    //  reachable from any location. A recorder with its own stream_host
    //  overrides this. Set host to '' to disable and use each site's IP.
    // -----------------------------------------------------------------
    'stream' => [
        'host'   => env('STREAM_HOST', 'stream.norissolutions.com'),
        'port'   => (int) env('STREAM_PORT', '8888'),
        'scheme' => env('STREAM_SCHEME', 'https'),
    ],
];
