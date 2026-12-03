<?php
declare(strict_types=1);

namespace App\Models;

final class PlaybackJob extends Model
{
    public function create(array $d): int
    {
        $stmt = $this->db->prepare(
            'INSERT INTO playback_jobs
              (company_id, camera_id, stream_name, start_time, end_time, status, requested_by)
             VALUES (:company_id, :camera_id, :stream_name, :start_time, :end_time, "pending", :requested_by)'
        );
        $stmt->execute([
            'company_id'   => $d['company_id'],
            'camera_id'    => $d['camera_id'],
            'stream_name'  => $d['stream_name'],
            'start_time'   => $d['start_time'],
            'end_time'     => $d['end_time'],
            'requested_by' => $d['requested_by'] ?? null,
        ]);
        return (int) $this->db->lastInsertId();
    }

    public function find(int $id, int $companyId): ?array
    {
        $stmt = $this->db->prepare(
            'SELECT * FROM playback_jobs WHERE id = :id AND company_id = :cid'
        );
        $stmt->execute(['id' => $id, 'cid' => $companyId]);
        return $stmt->fetch() ?: null;
    }

    /** Agent claims the oldest pending job for a set of camera ids. */
    public function claimPending(int $companyId, array $cameraIds): ?array
    {
        if (empty($cameraIds)) {
            return null;
        }
        $in = implode(',', array_map('intval', $cameraIds));
        $stmt = $this->db->prepare(
            "SELECT * FROM playback_jobs
             WHERE company_id = :cid AND status = 'pending' AND camera_id IN ($in)
             ORDER BY id ASC LIMIT 1"
        );
        $stmt->execute(['cid' => $companyId]);
        $job = $stmt->fetch();
        if (!$job) {
            return null;
        }
        $upd = $this->db->prepare(
            "UPDATE playback_jobs SET status='running' WHERE id = :id AND status='pending'"
        );
        $upd->execute(['id' => $job['id']]);
        return $job;
    }

    public function setStatus(int $id, string $status, ?string $hlsUrl = null, ?string $msg = null): void
    {
        $stmt = $this->db->prepare(
            'UPDATE playback_jobs SET status=:s, hls_url=:u, message=:m WHERE id=:id'
        );
        $stmt->execute(['s' => $status, 'u' => $hlsUrl, 'm' => $msg, 'id' => $id]);
    }
}
