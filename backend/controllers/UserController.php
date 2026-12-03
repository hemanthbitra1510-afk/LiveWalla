<?php
declare(strict_types=1);

namespace App\Controllers;

use App\Core\Response;
use App\Core\Validator;
use App\Core\Auth;
use App\Models\User;
use App\Models\EventLog;

final class UserController extends Controller
{
    private User $users;

    public function __construct(array $config)
    {
        parent::__construct($config);
        Auth::requireOwner($this->me);
        $this->users = new User();
    }

    public function index(): void
    {
        Response::ok($this->users->listByCompany($this->companyId()));
    }

    public function store(): void
    {
        $b = Response::body();
        $v = Validator::make($b, [
            'name'     => 'required|string|max:120',
            'email'    => 'required|email|max:190',
            'password' => 'required|string|min:8',
            'role'     => 'required|in:owner,manager,viewer',
        ]);
        if ($v->fails()) {
            Response::error('Please check the highlighted fields', 422, ['errors' => $v->errors()]);
        }
        if ($this->users->emailExists($b['email'])) {
            Response::error('That email is already registered', 409);
        }

        $id = $this->users->create([
            'company_id' => $this->companyId(),
            'name'       => $b['name'],
            'email'      => $b['email'],
            'password'   => $b['password'],
            'role'       => $b['role'],
        ]);
        (new EventLog())->record($this->companyId(), $this->userId(), 'add_user', 'user', $id, $b['name']);
        Response::created(['id' => $id], 'User added');
    }

    public function update(string $id): void
    {
        $b = Response::body();
        $v = Validator::make($b, [
            'name' => 'required|string|max:120',
            'role' => 'required|in:owner,manager,viewer',
        ]);
        if ($v->fails()) {
            Response::error('Please check the highlighted fields', 422, ['errors' => $v->errors()]);
        }
        $this->users->update((int) $id, $this->companyId(), [
            'name'     => $b['name'],
            'role'     => $b['role'],
            'enabled'  => (int) ($b['enabled'] ?? 1),
            'password' => $b['password'] ?? null,
        ]);
        (new EventLog())->record($this->companyId(), $this->userId(), 'edit_user', 'user', (int) $id, $b['name']);
        Response::ok(null, 'User updated');
    }

    public function destroy(string $id): void
    {
        if ((int) $id === $this->userId()) {
            Response::error('You cannot delete your own account', 422);
        }
        $this->users->delete((int) $id, $this->companyId());
        (new EventLog())->record($this->companyId(), $this->userId(), 'delete_user', 'user', (int) $id);
        Response::ok(null, 'User deleted');
    }
}
