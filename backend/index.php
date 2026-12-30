<?php
declare(strict_types=1);

/**
 * NORIS CCTV — API entry point.
 * Works whether the API is served from /backend, /backend/api, /api or the web root.
 */

ini_set('display_errors', '0');
error_reporting(E_ALL);

// --- CORS ---
$origin = $_SERVER['HTTP_ORIGIN'] ?? '*';
header("Access-Control-Allow-Origin: {$origin}");
header('Access-Control-Allow-Credentials: true');
header('Access-Control-Allow-Headers: Content-Type, Authorization, X-Requested-With, X-HTTP-Method-Override');
header('Access-Control-Allow-Methods: GET, POST, PUT, PATCH, DELETE, OPTIONS');
if (($_SERVER['REQUEST_METHOD'] ?? '') === 'OPTIONS') {
    http_response_code(204);
    exit;
}

// --- Autoloader (PSR-4 style: App\Foo\Bar -> foo/Bar.php) ---
spl_autoload_register(static function (string $class): void {
    if (!str_starts_with($class, 'App\\')) {
        return;
    }
    $rel   = substr($class, 4);                       // Controllers\DvrController
    $parts = explode('\\', $rel);
    $file  = array_pop($parts);                       // DvrController
    $dir   = strtolower(implode('/', $parts));        // controllers
    $path  = __DIR__ . ($dir === '' ? '/' : "/{$dir}/") . $file . '.php';
    if (is_file($path)) {
        require_once $path;
    }
});

$config = require __DIR__ . '/config/config.php';
\App\Config\Database::init($config);

// --- Resolve the request path, stripping whatever base the API is mounted at ---
$uri  = parse_url($_SERVER['REQUEST_URI'] ?? '/', PHP_URL_PATH) ?: '/';
$base = str_replace('\\', '/', dirname($_SERVER['SCRIPT_NAME'] ?? ''));
if ($base !== '' && $base !== '/' && str_starts_with($uri, $base)) {
    $uri = substr($uri, strlen($base));
}
$uri = preg_replace('#^/backend#', '', $uri) ?? $uri;
$uri = preg_replace('#^/api#', '', $uri) ?? $uri;
$uri = '/' . trim((string) $uri, '/');

$method = $_SERVER['REQUEST_METHOD'] ?? 'GET';
// The web host answers PUT and DELETE with "403 Forbidden" before they reach
// PHP, so the website and the app send them as POST and name them in a header.
$override = strtoupper((string) ($_SERVER['HTTP_X_HTTP_METHOD_OVERRIDE'] ?? ''));
if ($method === 'POST' && in_array($override, ['PUT', 'PATCH', 'DELETE'], true)) {
    $method = $override;
}
$routes = (require __DIR__ . '/routes/api.php')($config);

foreach ($routes as [$m, $path, $handler]) {
    if ($m !== $method) {
        continue;
    }
    $pattern = '#^' . preg_replace('#\{[a-zA-Z_]+\}#', '([^/]+)', $path) . '$#';
    if (preg_match($pattern, $uri, $matches)) {
        array_shift($matches);
        try {
            $handler(...$matches);
        } catch (\Throwable $e) {
            $msg = $config['app']['debug']
                ? $e->getMessage() . ' @ ' . $e->getFile() . ':' . $e->getLine()
                : 'Something went wrong. Please try again.';
            \App\Core\Response::error($msg, 500);
        }
        exit;
    }
}

\App\Core\Response::error("No such endpoint: {$method} {$uri}", 404);
