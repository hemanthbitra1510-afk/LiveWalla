<?php
declare(strict_types=1);

/**
 * Minimal PSR-4-style autoloader for the App\ namespace.
 * Maps sub-namespaces to backend directories. Because several files declare
 * more than one class (e.g. Support.php, MiscControllers.php), we also index
 * those explicitly.
 */

$base = dirname(__DIR__);

$map = [
    'App\\Config\\'      => $base . '/config/',
    'App\\Helpers\\'     => $base . '/helpers/',
    'App\\Middleware\\'  => $base . '/middleware/',
    'App\\Models\\'      => $base . '/models/',
    'App\\Services\\'    => $base . '/services/',
    'App\\Controllers\\' => $base . '/controllers/',
];

// Classes that live in multi-class files.
$aggregate = [
    'App\\Models\\EventLog'                  => $base . '/models/Support.php',
    'App\\Models\\Notification'              => $base . '/models/Support.php',
    'App\\Models\\Setting'                   => $base . '/models/Support.php',
    'App\\Models\\RefreshToken'              => $base . '/models/Support.php',
    'App\\Controllers\\LiveController'       => $base . '/controllers/MiscControllers.php',
    'App\\Controllers\\PlaybackController'   => $base . '/controllers/MiscControllers.php',
    'App\\Controllers\\UserController'       => $base . '/controllers/MiscControllers.php',
    'App\\Controllers\\SettingsController'   => $base . '/controllers/MiscControllers.php',
    'App\\Controllers\\LogController'        => $base . '/controllers/MiscControllers.php',
    'App\\Controllers\\NotificationController'=> $base . '/controllers/MiscControllers.php',
];

spl_autoload_register(function (string $class) use ($map, $aggregate): void {
    if (isset($aggregate[$class])) {
        require_once $aggregate[$class];
        return;
    }
    foreach ($map as $prefix => $dir) {
        if (str_starts_with($class, $prefix)) {
            $file = $dir . substr($class, strlen($prefix)) . '.php';
            if (is_file($file)) {
                require_once $file;
                return;
            }
        }
    }
});
