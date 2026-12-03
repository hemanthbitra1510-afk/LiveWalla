<?php
declare(strict_types=1);

namespace App\Middleware;

final class Cors
{
    public static function handle(string $originsCsv): void
    {
        $allowed = array_map('trim', explode(',', $originsCsv));
        $origin  = $_SERVER['HTTP_ORIGIN'] ?? '';

        if ($origin !== '' && (in_array('*', $allowed, true) || in_array($origin, $allowed, true))) {
            header("Access-Control-Allow-Origin: $origin");
            header('Vary: Origin');
        } elseif (in_array('*', $allowed, true)) {
            header('Access-Control-Allow-Origin: *');
        }

        header('Access-Control-Allow-Methods: GET, POST, PUT, DELETE, OPTIONS');
        header('Access-Control-Allow-Headers: Content-Type, Authorization, X-Requested-With');
        header('Access-Control-Allow-Credentials: true');
        header('Access-Control-Max-Age: 86400');

        if (($_SERVER['REQUEST_METHOD'] ?? '') === 'OPTIONS') {
            http_response_code(204);
            exit;
        }
    }
}
