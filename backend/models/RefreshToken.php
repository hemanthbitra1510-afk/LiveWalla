<?php
declare(strict_types=1);

namespace App\Models;

final class RefreshToken extends Model
{
    public function store(int $userId, string $token, int $ttl): void
    {
        $s = $this->db->prepare(
            'INSERT INTO refresh_tokens (user_id, token_hash, expires_at)
             VALUES (:u, :t, DATE_ADD(NOW(), INTERVAL :ttl SECOND))'
        );
        $s->execute(['u' => $userId, 't' => hash('sha256', $token), 'ttl' => $ttl]);
    }

    public function valid(string $token): ?array
    {
        $s = $this->db->prepare(
            'SELECT * FROM refresh_tokens
             WHERE token_hash = :t AND revoked = 0 AND expires_at > NOW() LIMIT 1'
        );
        $s->execute(['t' => hash('sha256', $token)]);
        return $s->fetch() ?: null;
    }

    /** Signs a user out everywhere (after a password reset). */
    public function revokeAllForUser(int $userId): void
    {
        $s = $this->db->prepare('UPDATE refresh_tokens SET revoked = 1 WHERE user_id = :u');
        $s->execute(['u' => $userId]);
    }

    public function revoke(string $token): void
    {
        $s = $this->db->prepare('UPDATE refresh_tokens SET revoked = 1 WHERE token_hash = :t');
        $s->execute(['t' => hash('sha256', $token)]);
    }
}
