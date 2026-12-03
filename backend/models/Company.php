<?php
declare(strict_types=1);

namespace App\Models;

final class Company extends Model
{
    public function create(string $name): int
    {
        $s = $this->db->prepare('INSERT INTO companies (name, enabled) VALUES (:n, 1)');
        $s->execute(['n' => trim($name)]);
        return (int) $this->db->lastInsertId();
    }

    public function find(int $id): ?array
    {
        $s = $this->db->prepare('SELECT * FROM companies WHERE id = :id LIMIT 1');
        $s->execute(['id' => $id]);
        return $s->fetch() ?: null;
    }
}
