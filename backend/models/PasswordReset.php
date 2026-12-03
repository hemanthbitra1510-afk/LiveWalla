<?php
declare(strict_types=1);

namespace App\Models;

final class PasswordReset extends Model
{
    /** Stores the hash of a freshly minted token and returns nothing. */
    public function store(int $userId, string $token, int $ttl, ?string $ip = null): void
    {
        $s = $this->db->prepare(
            'INSERT INTO password_resets (user_id, token_hash, expires_at, requested_ip)
             VALUES (:u, :t, DATE_ADD(NOW(), INTERVAL :ttl SECOND), :ip)'
        );
        $s->execute([
            'u'   => $userId,
            't'   => hash('sha256', $token),
            'ttl' => $ttl,
            'ip'  => $ip,
        ]);
    }

    /** The matching row if the token is unused and still in date, else null. */
    public function valid(string $token): ?array
    {
        $s = $this->db->prepare(
            'SELECT * FROM password_resets
             WHERE token_hash = :t AND used = 0 AND expires_at > NOW() LIMIT 1'
        );
        $s->execute(['t' => hash('sha256', $token)]);
        return $s->fetch() ?: null;
    }

    /** Burns a single token once it has been redeemed. */
    public function consume(string $token): void
    {
        $s = $this->db->prepare('UPDATE password_resets SET used = 1 WHERE token_hash = :t');
        $s->execute(['t' => hash('sha256', $token)]);
    }

    /** Invalidates every outstanding link for a user (new request, or after a reset). */
    public function invalidateForUser(int $userId): void
    {
        $s = $this->db->prepare('UPDATE password_resets SET used = 1 WHERE user_id = :u AND used = 0');
        $s->execute(['u' => $userId]);
    }

    /** How many links this user asked for in the last $seconds — simple abuse brake. */
    public function recentCount(int $userId, int $seconds): int
    {
        $s = $this->db->prepare(
            'SELECT COUNT(*) FROM password_resets
             WHERE user_id = :u AND created_at > DATE_SUB(NOW(), INTERVAL :s SECOND)'
        );
        $s->execute(['u' => $userId, 's' => $seconds]);
        return (int) $s->fetchColumn();
    }
}
