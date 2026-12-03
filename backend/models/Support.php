<?php
declare(strict_types=1);

namespace App\Models;

final class EventLog extends Model
{
    public function record(?int $companyId, ?int $userId, string $action,
                           ?string $entityType = null, ?int $entityId = null, ?string $detail = null): void
    {
        $this->db->prepare(
            'INSERT INTO event_logs (company_id, user_id, action, entity_type, entity_id, detail, ip_address)
             VALUES (?, ?, ?, ?, ?, ?, ?)'
        )->execute([
            $companyId, $userId, $action, $entityType, $entityId, $detail,
            $_SERVER['REMOTE_ADDR'] ?? null,
        ]);
    }

    public function recent(int $companyId, int $limit = 50): array
    {
        $limit = max(1, min(500, $limit));
        $stmt = $this->db->prepare(
            'SELECT e.*, u.name AS user_name FROM event_logs e
             LEFT JOIN users u ON u.id = e.user_id
             WHERE e.company_id = ? ORDER BY e.created_at DESC LIMIT ' . $limit
        );
        $stmt->execute([$companyId]);
        return $stmt->fetchAll();
    }
}

final class Notification extends Model
{
    public function unread(int $companyId): array
    {
        $stmt = $this->db->prepare(
            'SELECT * FROM notifications WHERE company_id = ? ORDER BY created_at DESC LIMIT 100'
        );
        $stmt->execute([$companyId]);
        return $stmt->fetchAll();
    }

    public function markRead(int $id, int $companyId): void
    {
        $this->db->prepare('UPDATE notifications SET is_read = 1 WHERE id = ? AND company_id = ?')
            ->execute([$id, $companyId]);
    }
}

final class Setting extends Model
{
    public function all(int $companyId): array
    {
        $stmt = $this->db->prepare('SELECT skey, svalue FROM settings WHERE company_id = ?');
        $stmt->execute([$companyId]);
        $out = [];
        foreach ($stmt->fetchAll() as $r) {
            $out[$r['skey']] = $r['svalue'];
        }
        return $out;
    }

    public function put(int $companyId, string $key, ?string $value): void
    {
        $this->db->prepare(
            'INSERT INTO settings (company_id, skey, svalue) VALUES (?, ?, ?)
             ON DUPLICATE KEY UPDATE svalue = VALUES(svalue)'
        )->execute([$companyId, $key, $value]);
    }
}

final class RefreshToken extends Model
{
    public function store(int $userId, string $hash, string $expires): void
    {
        $this->db->prepare(
            'INSERT INTO refresh_tokens (user_id, token_hash, user_agent, ip_address, expires_at)
             VALUES (?, ?, ?, ?, ?)'
        )->execute([
            $userId, $hash,
            substr($_SERVER['HTTP_USER_AGENT'] ?? '', 0, 255),
            $_SERVER['REMOTE_ADDR'] ?? null,
            $expires,
        ]);
    }

    public function findValid(string $hash): ?array
    {
        $stmt = $this->db->prepare(
            'SELECT * FROM refresh_tokens
             WHERE token_hash = ? AND revoked = 0 AND expires_at > CURRENT_TIMESTAMP LIMIT 1'
        );
        $stmt->execute([$hash]);
        return $stmt->fetch() ?: null;
    }

    public function revoke(string $hash): void
    {
        $this->db->prepare('UPDATE refresh_tokens SET revoked = 1 WHERE token_hash = ?')
            ->execute([$hash]);
    }

    public function revokeAllForUser(int $userId): void
    {
        $this->db->prepare('UPDATE refresh_tokens SET revoked = 1 WHERE user_id = ?')
            ->execute([$userId]);
    }
}
