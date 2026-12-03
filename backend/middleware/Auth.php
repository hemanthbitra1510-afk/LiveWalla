<?php
declare(strict_types=1);

namespace App\Middleware;

use App\Helpers\Jwt;
use App\Helpers\Response;
use RuntimeException;

/**
 * Verifies the Bearer access token and returns the authenticated principal:
 *   ['user_id' => int, 'company_id' => int, 'role' => string]
 */
final class Auth
{
    public static function user(array $jwtCfg): array
    {
        $token = self::bearer();
        if ($token === null) {
            Response::error('Authorization token missing', 401);
        }
        try {
            $payload = Jwt::decode($token, $jwtCfg['secret']);
        } catch (RuntimeException $e) {
            Response::error($e->getMessage(), 401);
        }
        if (($payload['type'] ?? '') !== 'access') {
            Response::error('Invalid token type', 401);
        }
        return [
            'user_id'    => (int) ($payload['sub'] ?? 0),
            'company_id' => (int) ($payload['company_id'] ?? 0),
            'role'       => (string) ($payload['role'] ?? ''),
        ];
    }

    /** Guard that requires the owner role. */
    public static function requireOwner(array $principal): void
    {
        if (($principal['role'] ?? '') !== 'owner') {
            Response::error('Owner privileges required', 403);
        }
    }

    private static function bearer(): ?string
    {
        $header = $_SERVER['HTTP_AUTHORIZATION']
            ?? $_SERVER['REDIRECT_HTTP_AUTHORIZATION']
            ?? '';
        if (preg_match('/Bearer\s+(\S+)/i', $header, $m)) {
            return $m[1];
        }
        return null;
    }
}
