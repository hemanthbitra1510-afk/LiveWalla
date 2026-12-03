<?php
declare(strict_types=1);

namespace App\Core;

final class Response
{
    public static function json(array $payload, int $code = 200): never
    {
        http_response_code($code);
        header('Content-Type: application/json; charset=utf-8');
        echo json_encode($payload, JSON_UNESCAPED_SLASHES);
        exit;
    }

    public static function ok(mixed $data = null, string $message = 'OK'): never
    {
        self::json(['success' => true, 'message' => $message, 'data' => $data], 200);
    }

    public static function created(mixed $data = null, string $message = 'Created'): never
    {
        self::json(['success' => true, 'message' => $message, 'data' => $data], 201);
    }

    public static function error(string $message, int $code = 400, array $extra = []): never
    {
        self::json(array_merge(['success' => false, 'message' => $message], $extra), $code);
    }

    /** Decoded JSON request body (falls back to form data). */
    public static function body(): array
    {
        $raw = file_get_contents('php://input') ?: '';
        $j   = json_decode($raw, true);
        if (is_array($j)) {
            return $j;
        }
        return $_POST ?: [];
    }
}
