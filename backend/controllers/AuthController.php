<?php
declare(strict_types=1);

namespace App\Controllers;

use App\Core\Response;
use App\Core\Validator;
use App\Core\Auth;
use App\Helpers\Jwt;
use App\Models\User;
use App\Models\Company;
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

    /** Creates a company + its owner account. */
    public function register(): void
    {
        $b = Response::body();
        $v = Validator::make($b, [
            'company'  => 'required|string|max:150',
            'name'     => 'required|string|max:120',
            'email'    => 'required|email|max:190',
            'password' => 'required|string|min:8|max:100',
        ]);
        if ($v->fails()) {
            Response::error('Validation failed', 422, ['errors' => $v->errors()]);
        }

        $users = new User();
        if ($users->emailExists($b['email'])) {
            Response::error('That email is already registered', 409);
        }

        $companyId = (new Company())->create($b['company']);
        $userId    = $users->create([
            'company_id' => $companyId,
            'name'       => $b['name'],
            'email'      => $b['email'],
            'password'   => $b['password'],
            'role'       => 'owner',
        ]);

        (new EventLog())->record($companyId, $userId, 'register', 'company', $companyId, $b['company']);
        $user = $users->find($userId);
        Response::created($this->issue($user), 'Account created');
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
