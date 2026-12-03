<?php
declare(strict_types=1);

namespace App\Core;

use App\Helpers\Jwt;

final class Auth
{
    /** Reads the bearer token from headers (handles Apache/CGI variations). */
    public static function bearer(): ?string
    {
        $h = $_SERVER['HTTP_AUTHORIZATION']
            ?? $_SERVER['REDIRECT_HTTP_AUTHORIZATION']
            ?? '';
        if ($h === '' && function_exists('apache_request_headers')) {
            $all = apache_request_headers();
            $h   = $all['Authorization'] ?? $all['authorization'] ?? '';
        }
        if (preg_match('/Bearer\s+(.+)/i', (string) $h, $m)) {
            return trim($m[1]);
        }
        return null;
    }

    /** Returns claims for a valid access token, else null. */
    public static function user(array $cfg): ?array
    {
        $tok = self::bearer();
        if ($tok === null) {
            return null;
        }
        $claims = Jwt::decode($tok, $cfg['jwt']['secret']);
        if ($claims === null || ($claims['typ'] ?? '') !== 'access') {
            return null;
        }
        return $claims;
    }

    public static function requireUser(?array $me): array
    {
        if ($me === null) {
            Response::error('Unauthorized', 401);
        }
        return $me;
    }

    public static function requireOwner(?array $me): array
    {
        $me = self::requireUser($me);
        if (($me['role'] ?? '') !== 'owner') {
            Response::error('Owner permission required', 403);
        }
        return $me;
    }

    /** Owners and managers may add and edit; only owners may delete. */
    public static function requireManager(?array $me): array
    {
        $me = self::requireUser($me);
        if (!in_array($me['role'] ?? '', ['owner', 'manager'], true)) {
            Response::error('Manager permission required', 403);
        }
        return $me;
    }
}
