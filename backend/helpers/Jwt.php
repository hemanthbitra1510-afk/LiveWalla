<?php
declare(strict_types=1);

namespace App\Helpers;

final class Jwt
{
    private static function b64(string $s): string
    {
        return rtrim(strtr(base64_encode($s), '+/', '-_'), '=');
    }

    private static function unb64(string $s): string
    {
        return base64_decode(strtr($s, '-_', '+/')) ?: '';
    }

    public static function encode(array $claims, string $secret, int $ttl, string $issuer): string
    {
        $now     = time();
        $payload = array_merge($claims, ['iat' => $now, 'exp' => $now + $ttl, 'iss' => $issuer]);
        $h       = self::b64(json_encode(['typ' => 'JWT', 'alg' => 'HS256']));
        $p       = self::b64(json_encode($payload));
        $sig     = self::b64(hash_hmac('sha256', "$h.$p", $secret, true));
        return "$h.$p.$sig";
    }

    /** Returns claims array, or null when invalid/expired. */
    public static function decode(string $token, string $secret): ?array
    {
        $parts = explode('.', $token);
        if (count($parts) !== 3) {
            return null;
        }
        [$h, $p, $sig] = $parts;
        $expected = self::b64(hash_hmac('sha256', "$h.$p", $secret, true));
        if (!hash_equals($expected, $sig)) {
            return null;
        }
        $claims = json_decode(self::unb64($p), true);
        if (!is_array($claims)) {
            return null;
        }
        if (isset($claims['exp']) && time() >= (int) $claims['exp']) {
            return null;
        }
        return $claims;
    }
}
