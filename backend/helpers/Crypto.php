<?php
declare(strict_types=1);

namespace App\Helpers;

/** AES-256-GCM encryption for secrets stored at rest (DVR passwords). */
final class Crypto
{
    private const CIPHER = 'aes-256-gcm';

    private static function key(string $raw): string
    {
        return hash('sha256', $raw, true);
    }

    public static function encrypt(string $plain, string $keyRaw): string
    {
        $iv  = random_bytes(12);
        $tag = '';
        $ct  = openssl_encrypt($plain, self::CIPHER, self::key($keyRaw), OPENSSL_RAW_DATA, $iv, $tag);
        if ($ct === false) {
            return '';
        }
        return base64_encode($iv . $tag . $ct);
    }

    public static function decrypt(string $blob, string $keyRaw): string
    {
        $bin = base64_decode($blob, true);
        if ($bin === false || strlen($bin) < 29) {
            return '';
        }
        $iv  = substr($bin, 0, 12);
        $tag = substr($bin, 12, 16);
        $ct  = substr($bin, 28);
        $out = openssl_decrypt($ct, self::CIPHER, self::key($keyRaw), OPENSSL_RAW_DATA, $iv, $tag);
        return $out === false ? '' : $out;
    }
}
