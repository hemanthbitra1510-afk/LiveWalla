<?php
declare(strict_types=1);

namespace App\Helpers;

final class Logger
{
    public static function write(string $level, string $message, array $ctx = []): void
    {
        $dir = dirname(__DIR__) . '/logs';
        if (!is_dir($dir)) {
            @mkdir($dir, 0775, true);
        }
        $line = sprintf(
            "[%s] %s: %s %s\n",
            date('Y-m-d H:i:s'),
            strtoupper($level),
            $message,
            $ctx ? json_encode($ctx, JSON_UNESCAPED_SLASHES) : ''
        );
        @file_put_contents($dir . '/app.log', $line, FILE_APPEND | LOCK_EX);
    }

    public static function info(string $m, array $c = []): void  { self::write('info', $m, $c); }
    public static function error(string $m, array $c = []): void { self::write('error', $m, $c); }
}
