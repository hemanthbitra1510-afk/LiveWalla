<?php
declare(strict_types=1);

namespace App\Models;

final class User extends Model
{
    public function findByEmail(string $email): ?array
    {
        $s = $this->db->prepare(
            'SELECT u.*, c.name AS company_name
             FROM users u JOIN companies c ON c.id = u.company_id
             WHERE u.email = :e AND u.enabled = 1 LIMIT 1'
        );
        $s->execute(['e' => strtolower(trim($email))]);
        return $s->fetch() ?: null;
    }

    public function find(int $id): ?array
    {
        $s = $this->db->prepare(
            'SELECT u.*, c.name AS company_name
             FROM users u JOIN companies c ON c.id = u.company_id
             WHERE u.id = :id LIMIT 1'
        );
        $s->execute(['id' => $id]);
        return $s->fetch() ?: null;
    }

    public function listByCompany(int $companyId): array
    {
        $s = $this->db->prepare(
            'SELECT id, name, email, role, enabled, created_at
             FROM users WHERE company_id = :c ORDER BY id'
        );
        $s->execute(['c' => $companyId]);
        return $s->fetchAll();
    }

    public function create(array $d): int
    {
        $s = $this->db->prepare(
            'INSERT INTO users (company_id, name, email, password_hash, role, enabled)
             VALUES (:company_id, :name, :email, :password_hash, :role, 1)'
        );
        $s->execute([
            'company_id'    => $d['company_id'],
            'name'          => $d['name'],
            'email'         => strtolower(trim($d['email'])),
            'password_hash' => $d['password_hash'] ?? password_hash($d['password'], PASSWORD_DEFAULT),
            'role'          => $d['role'] ?? 'viewer',
        ]);
        return (int) $this->db->lastInsertId();
    }

    public function update(int $id, int $companyId, array $d): void
    {
        $sql    = 'UPDATE users SET name = :name, role = :role, enabled = :enabled';
        $params = [
            'name'    => $d['name'],
            'role'    => $d['role'],
            'enabled' => (int) $d['enabled'],
            'id'      => $id,
            'c'       => $companyId,
        ];
        if (!empty($d['password'])) {
            $sql .= ', password_hash = :ph';
            $params['ph'] = password_hash($d['password'], PASSWORD_DEFAULT);
        }
        $sql .= ' WHERE id = :id AND company_id = :c';
        $this->db->prepare($sql)->execute($params);
    }

    public function setContact(int $id, string $contact): void
    {
        $s = $this->db->prepare('UPDATE users SET contact = :c WHERE id = :id');
        $s->execute(['c' => $contact, 'id' => $id]);
    }

    public function setPassword(int $id, string $password): void
    {
        $s = $this->db->prepare('UPDATE users SET password_hash = :ph WHERE id = :id');
        $s->execute(['ph' => password_hash($password, PASSWORD_DEFAULT), 'id' => $id]);
    }

    public function delete(int $id, int $companyId): void
    {
        $s = $this->db->prepare('DELETE FROM users WHERE id = :id AND company_id = :c AND role <> "owner"');
        $s->execute(['id' => $id, 'c' => $companyId]);
    }

    public function emailExists(string $email): bool
    {
        $s = $this->db->prepare('SELECT COUNT(*) FROM users WHERE email = :e');
        $s->execute(['e' => strtolower(trim($email))]);
        return (int) $s->fetchColumn() > 0;
    }
}
