<?php
declare(strict_types=1);

/**
 * Standalone login endpoint: POST /backend/login.php
 * Works without mod_rewrite. Reuses the same AuthController as the router.
 * Body: { "email": "...", "password": "..." }
 */

use App\Config\Database;
use App\Controllers\AuthController;
use App\Helpers\Logger;
use App\Helpers\Response;
use App\Middleware\Cors;

require __DIR__ . '/config/autoload.php';
$config = require __DIR__ . '/config/config.php';

error_reporting(E_ALL);
ini_set('display_errors', $config['app']['debug'] ? '1' : '0');

Cors::handle($config['app']['cors_origins']);

try {
    Database::connect($config['db']);
} catch (\Throwable $e) {
    Logger::error('DB boot failed', ['err' => $e->getMessage()]);
    Response::error($config['app']['debug'] ? $e->getMessage() : 'Service unavailable', 503);
}

try {
    (new AuthController($config))->login();
} catch (\Throwable $e) {
    Logger::error('login.php error', ['err' => $e->getMessage(), 'file' => $e->getFile() . ':' . $e->getLine()]);
    $status = $e->getCode() >= 400 && $e->getCode() < 600 ? (int) $e->getCode() : 500;
    Response::error($config['app']['debug'] ? $e->getMessage() : 'Internal server error', $status);
}
