<?php
declare(strict_types=1);

namespace App\Controllers;

use App\Core\Response;
use App\Core\Validator;
use App\Core\Auth;
use App\Helpers\AuthMailer;
use App\Helpers\Jwt;
use App\Middleware\RateLimit;
use App\Models\User;
use App\Models\PasswordReset;
use App\Models\PendingRegistration;
use App\Models\RefreshToken;
use App\Models\EventLog;

final class AuthController extends Controller
{
    private function issue(array $user): array
    {
        $j       = $this->config['jwt'];
        $access  = Jwt::encode(
            ['sub' => (int) $user['id'], 'cid' => (int) $user['company_id'],
             'role' => $user['role'], 'typ' => 'access'],
            $j['secret'], $j['access_ttl'], $j['issuer']
        );
        $refresh = bin2hex(random_bytes(32));
        (new RefreshToken())->store((int) $user['id'], $refresh, $j['refresh_ttl']);

        return [
            'access_token'  => $access,
            'refresh_token' => $refresh,
            'expires_in'    => $j['access_ttl'],
            'user'          => [
                'id'      => (int) $user['id'],
                'name'    => $user['name'],
                'email'   => $user['email'],
                'role'    => $user['role'],
                'company' => $user['company_name'] ?? null,
            ],
        ];
    }

    /** Saves the sign-up and emails a link; the account is made by verifyEmail(). */
    public function register(): void
    {
        $b = Response::body();
        $v = Validator::make($b, [
            'company'  => 'required|string|max:150',
            'name'     => 'required|string|max:120',
            'email'    => 'required|email|max:190',
            'contact'  => 'required|string|max:30',
            'password' => 'required|string|min:8|max:100',
        ]);
        if ($v->fails()) {
            Response::error('Validation failed', 422, ['errors' => $v->errors()]);
        }
        // Kept as digits only, with an optional leading + for the country code.
        $b['contact'] = preg_replace('/[\s().-]+/', '', $b['contact']);
        if (!preg_match('/^\+?[0-9]{10,15}$/D', $b['contact'])) {
            Response::error('Enter a valid contact number (10 to 15 digits)', 422);
        }

        RateLimit::check('register', 10, 3600);

        if ((new User())->emailExists($b['email'])) {
            Response::error('That email is already registered', 409);
        }

        $ttl   = $this->config['auth_mail']['verify_ttl'];
        $token = bin2hex(random_bytes(32));
        (new PendingRegistration())->store($b, $token, $ttl);

        $sent = (new AuthMailer($this->config))->verification(
            trim($b['email']), trim($b['name']), trim($b['company']), $b['contact'], $token, intdiv($ttl, 60)
        );
        if (!$sent) {
            Response::error('We could not send the verification email. Please try again in a few minutes.', 502);
        }
        Response::ok(
            ['verification_required' => true],
            'We have sent a verification link to ' . trim($b['email']) . '. Open it to finish creating your account.'
        );
    }

    /** Opens the emailed link: creates the account and signs its owner in. */
    public function verifyEmail(): void
    {
        $userId = (new PendingRegistration())->confirm($this->token(Response::body()));
        if ($userId === null) {
            Response::error('This verification link has expired or has already been used', 410);
        }

        $user = (new User())->find($userId);
        $cid  = (int) $user['company_id'];
        (new EventLog())->record($cid, $userId, 'register', 'company', $cid, $user['company_name']);
        Response::created($this->issue($user), 'Email verified');
    }

    /** Emails a reset link. The reply never says whether the account exists. */
    public function forgotPassword(): void
    {
        $b = Response::body();
        $v = Validator::make($b, ['email' => 'required|string|email|max:190']);
        if ($v->fails()) {
            Response::error('Enter a valid email address', 422, ['errors' => $v->errors()]);
        }
        RateLimit::check('forgot-password', 10, 3600);

        $user   = (new User())->findByEmail($b['email']);
        $resets = new PasswordReset();
        // At most 3 links per account every 15 minutes.
        if ($user !== null && $resets->recentCount((int) $user['id'], 900) < 3) {
            $ttl   = $this->config['auth_mail']['reset_ttl'];
            $token = bin2hex(random_bytes(32));
            $resets->invalidateForUser((int) $user['id']);
            $resets->store((int) $user['id'], $token, $ttl, $_SERVER['REMOTE_ADDR'] ?? null);
            // A failure is logged by the mailer; saying so here would reveal the account.
            (new AuthMailer($this->config))->passwordReset(
                $user['email'], $user['name'], (string) $user['company_name'],
                (string) ($user['contact'] ?? ''), $token, intdiv($ttl, 60)
            );
        }
        Response::ok(null, 'If that email is registered, a reset link is on its way.');
    }

    /** Lets the reset page check its link before showing the form. */
    public function verifyResetToken(): void
    {
        $user = $this->resetUser(Response::body());
        Response::ok(['email' => $user['email']]);
    }

    public function resetPassword(): void
    {
        $b = Response::body();
        $v = Validator::make($b, ['password' => 'required|string|min:8|max:100']);
        if ($v->fails()) {
            Response::error('Validation failed', 422, ['errors' => $v->errors()]);
        }
        if ($b['password'] !== ($b['password_confirmation'] ?? null)) {
            Response::error('The two passwords do not match', 422);
        }

        $user = $this->resetUser($b);
        $id = (int) $user['id'];
        (new User())->setPassword($id, $b['password']);
        (new PasswordReset())->invalidateForUser($id);
        (new RefreshToken())->revokeAllForUser($id);
        (new EventLog())->record((int) $user['company_id'], $id, 'reset_password', 'user', $id);
        Response::ok(null, 'Password changed');
    }

    private function token(array $b): string
    {
        $t = $b['token'] ?? '';
        return is_string($t) ? $t : '';
    }

    /** The enabled user a reset link belongs to, or an error reply for a stale link. */
    private function resetUser(array $b): array
    {
        $row  = (new PasswordReset())->valid($this->token($b));
        $user = $row === null ? null : (new User())->find((int) $row['user_id']);
        if ($user === null || (int) $user['enabled'] !== 1) {
            Response::error('This reset link has expired or has already been used', 410);
        }
        return $user;
    }

    public function login(): void
    {
        $b = Response::body();
        $v = Validator::make($b, ['email' => 'required|email', 'password' => 'required|string']);
        if ($v->fails()) {
            Response::error('Email and password are required', 422, ['errors' => $v->errors()]);
        }

        $user = (new User())->findByEmail($b['email']);
        if ($user === null || !password_verify($b['password'], $user['password_hash'])) {
            // Right password, but the emailed link was never opened.
            $pending = $user === null ? (new PendingRegistration())->findByEmail($b['email']) : null;
            if ($pending !== null && password_verify($b['password'], $pending['password_hash'])) {
                Response::error('Please verify your email first. Open the link we sent you, or register again on the website to get a new one.', 403);
            }
            Response::error('Incorrect email or password', 401);
        }

        (new EventLog())->record((int) $user['company_id'], (int) $user['id'], 'login', 'user', (int) $user['id']);
        Response::ok($this->issue($user), 'Signed in');
    }

    public function refresh(): void
    {
        $b   = Response::body();
        $tok = $b['refresh_token'] ?? '';
        if ($tok === '') {
            Response::error('refresh_token is required', 422);
        }
        $rt  = new RefreshToken();
        $row = $rt->valid($tok);
        if ($row === null) {
            Response::error('Session expired, please sign in again', 401);
        }
        $user = (new User())->find((int) $row['user_id']);
        if ($user === null) {
            Response::error('Account not found', 401);
        }
        $rt->revoke($tok);
        Response::ok($this->issue($user), 'Session refreshed');
    }

    public function logout(): void
    {
        $b   = Response::body();
        $tok = $b['refresh_token'] ?? '';
        if ($tok !== '') {
            (new RefreshToken())->revoke($tok);
        }
        Response::ok(null, 'Signed out');
    }

    public function me(): void
    {
        $me   = Auth::requireUser($this->me);
        $user = (new User())->find((int) $me['sub']);
        if ($user === null) {
            Response::error('Account not found', 404);
        }
        Response::ok([
            'id'      => (int) $user['id'],
            'name'    => $user['name'],
            'email'   => $user['email'],
            'role'    => $user['role'],
            'company' => $user['company_name'],
        ]);
    }
}
