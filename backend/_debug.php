<?php
// Temporary diagnostic — DELETE after use.
// Visit: https://cctv.norissolutions.com/backend/_debug.php/dvrs
header('Content-Type: application/json');
echo json_encode([
    'REQUEST_URI' => $_SERVER['REQUEST_URI'] ?? null,
    'SCRIPT_NAME' => $_SERVER['SCRIPT_NAME'] ?? null,
    'PATH_INFO'   => $_SERVER['PATH_INFO'] ?? null,
    'dirname_SCRIPT_NAME' => dirname($_SERVER['SCRIPT_NAME'] ?? ''),
    'has_authorization' => isset($_SERVER['HTTP_AUTHORIZATION']) || isset($_SERVER['REDIRECT_HTTP_AUTHORIZATION']),
], JSON_PRETTY_PRINT);
