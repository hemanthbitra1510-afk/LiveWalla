<?php
declare(strict_types=1);

use App\Controllers\AuthController;
use App\Controllers\DvrController;
use App\Controllers\CameraController;
use App\Controllers\LiveController;
use App\Controllers\PlaybackController;
use App\Controllers\DashboardController;
use App\Controllers\UserController;

/**
 * Route table: [METHOD, PATH, handler]
 * {id} in a path is captured and passed to the handler.
 */
return static function (array $cfg): array {
    return [
        ['GET',    '/health',        fn () => \App\Core\Response::ok(['status' => 'ok', 'time' => date('c')])],

        ['POST',   '/register',      fn () => (new AuthController($cfg))->register()],
        ['POST',   '/verify-email',  fn () => (new AuthController($cfg))->verifyEmail()],
        ['POST',   '/forgot-password',       fn () => (new AuthController($cfg))->forgotPassword()],
        ['POST',   '/reset-password/verify', fn () => (new AuthController($cfg))->verifyResetToken()],
        ['POST',   '/reset-password',        fn () => (new AuthController($cfg))->resetPassword()],
        ['POST',   '/login',         fn () => (new AuthController($cfg))->login()],
        ['POST',   '/refresh',       fn () => (new AuthController($cfg))->refresh()],
        ['POST',   '/logout',        fn () => (new AuthController($cfg))->logout()],
        ['GET',    '/me',            fn () => (new AuthController($cfg))->me()],

        ['GET',    '/dashboard',     fn () => (new DashboardController($cfg))->index()],

        ['GET',    '/dvrs',          fn () => (new DvrController($cfg))->index()],
        ['POST',   '/dvrs',          fn () => (new DvrController($cfg))->store()],
        ['GET',    '/dvrs/{id}',     fn ($id) => (new DvrController($cfg))->show($id)],
        ['PUT',    '/dvrs/{id}',     fn ($id) => (new DvrController($cfg))->update($id)],
        ['DELETE', '/dvrs/{id}',     fn ($id) => (new DvrController($cfg))->destroy($id)],

        ['GET',    '/cameras',       fn () => (new CameraController($cfg))->index()],
        ['POST',   '/cameras',       fn () => (new CameraController($cfg))->store()],
        ['GET',    '/cameras/{id}',  fn ($id) => (new CameraController($cfg))->show($id)],
        ['PUT',    '/cameras/{id}',  fn ($id) => (new CameraController($cfg))->update($id)],
        ['DELETE', '/cameras/{id}',  fn ($id) => (new CameraController($cfg))->destroy($id)],
        ['GET',    '/cameras/{id}/setup', fn ($id) => (new CameraController($cfg))->setup($id)],

        ['GET',    '/live',          fn () => (new LiveController($cfg))->index()],

        ['POST',   '/playback/start', fn () => (new PlaybackController($cfg))->start()],
        ['GET',    '/playback/jobs',  fn () => (new PlaybackController($cfg))->jobs()],
        ['POST',   '/playback/stop',  fn () => (new PlaybackController($cfg))->stop()],
        ['GET',    '/playback/recordings', fn () => (new PlaybackController($cfg))->recordings()],
        ['POST',   '/playback/recordings', fn () => (new PlaybackController($cfg))->report()],

        ['GET',    '/users',         fn () => (new UserController($cfg))->index()],
        ['POST',   '/users',         fn () => (new UserController($cfg))->store()],
        ['PUT',    '/users/{id}',    fn ($id) => (new UserController($cfg))->update($id)],
        ['DELETE', '/users/{id}',    fn ($id) => (new UserController($cfg))->destroy($id)],
    ];
};
