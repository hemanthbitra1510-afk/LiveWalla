<?php
declare(strict_types=1);

namespace App\Models;

final class EventLog extends Model
{
    public function record(int $companyId, ?int $userId, string $action, string $entity, ?int $entityId, ?string $detail = null): void
    {
        $s = $this->db->prepare(
            'INSERT INTO event_logs (company_id, user_id, action, entity, entity_id, detail, ip)
             VALUES (:c, :u, :a, :e, :eid, :d, :ip)'
        );
        $s->execute([
            'c'   => $companyId,
            'u'   => $userId,
            'a'   => $action,
            'e'   => $entity,
            'eid' => $entityId,
            'd'   => $detail,
            'ip'  => $_SERVER['REMOTE_ADDR'] ?? null,
        ]);
    }

    public function recent(int $companyId, int $limit = 20): array
    {
        $limit = max(1, min(100, $limit));
        $s = $this->db->prepare(
            "SELECT e.*, u.name AS user_name
             FROM event_logs e LEFT JOIN users u ON u.id = e.user_id
             WHERE e.company_id = :c ORDER BY e.id DESC LIMIT {$limit}"
        );
        $s->execute(['c' => $companyId]);
        return $s->fetchAll();
    }
}
