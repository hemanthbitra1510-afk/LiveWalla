<?php
declare(strict_types=1);

namespace App\Models;

final class Camera extends Model
{
    /** Cameras joined with their DVR's delivery settings (for building HLS URLs). */
    private const SELECT = 'c.id, c.company_id, c.dvr_id, c.camera_ip, c.name, c.channel_no, c.stream_type,
        c.stream_name, c.location, c.enabled, c.created_at,
        d.name AS dvr_name, d.brand, d.public_ip, d.local_ip, d.http_port, d.site_scheme,
        d.location AS dvr_location';

    public function list(int $companyId, ?int $dvrId = null, string $q = ''): array
    {
        $sql    = 'SELECT ' . self::SELECT . ' FROM cameras c
                   JOIN dvrs d ON d.id = c.dvr_id
                   WHERE c.company_id = :c';
        $params = ['c' => $companyId];
        if ($dvrId !== null) {
            $sql .= ' AND c.dvr_id = :d';
            $params['d'] = $dvrId;
        }
        if ($q !== '') {
            $sql .= ' AND (c.name LIKE :q OR c.stream_name LIKE :q OR c.location LIKE :q OR c.camera_ip LIKE :q)';
            $params['q'] = "%{$q}%";
        }
        $sql .= ' ORDER BY COALESCE(NULLIF(c.location, ""), d.location), c.name';
        $s = $this->db->prepare($sql);
        $s->execute($params);
        return $s->fetchAll();
    }

    public function find(int $id, int $companyId): ?array
    {
        $s = $this->db->prepare(
            'SELECT ' . self::SELECT . ' FROM cameras c
             JOIN dvrs d ON d.id = c.dvr_id
             WHERE c.id = :id AND c.company_id = :c LIMIT 1'
        );
        $s->execute(['id' => $id, 'c' => $companyId]);
        return $s->fetch() ?: null;
    }

    /**
     * Stream names are unique PER COMPANY: company A and company B may both use
     * "cam1", but one company cannot reuse it twice.
     */
    public function streamNameExists(int $companyId, string $streamName, ?int $excludeId = null): bool
    {
        $sql    = 'SELECT COUNT(*) FROM cameras WHERE company_id = :c AND stream_name = :s';
        $params = ['c' => $companyId, 's' => $streamName];
        if ($excludeId !== null) {
            $sql .= ' AND id <> :e';
            $params['e'] = $excludeId;
        }
        $s = $this->db->prepare($sql);
        $s->execute($params);
        return (int) $s->fetchColumn() > 0;
    }

    /**
     * True when another camera in this company already uses the given value
     * for the given column. Blank values never clash — several cameras may
     * sit behind an NVR with no address of their own.
     */
    public function fieldTaken(int $companyId, string $column, ?string $value, ?int $excludeId = null): bool
    {
        if ($value === null || trim($value) === '') {
            return false;
        }
        if (!in_array($column, ['name', 'camera_ip', 'stream_name'], true)) {
            return false;   // never interpolate an unchecked column name
        }
        $sql    = "SELECT COUNT(*) FROM cameras WHERE company_id = :c AND {$column} = :v";
        $params = ['c' => $companyId, 'v' => trim($value)];
        if ($excludeId !== null) {
            $sql .= ' AND id <> :e';
            $params['e'] = $excludeId;
        }
        $s = $this->db->prepare($sql);
        $s->execute($params);
        return (int) $s->fetchColumn() > 0;
    }

    public function create(array $d): int
    {
        $s = $this->db->prepare(
            'INSERT INTO cameras
             (company_id, dvr_id, camera_ip, name, channel_no, stream_type, stream_name, rtsp_url, location, enabled)
             VALUES
             (:company_id, :dvr_id, :camera_ip, :name, :channel_no, :stream_type, :stream_name, :rtsp_url, :location, :enabled)'
        );
        $s->execute($d);
        return (int) $this->db->lastInsertId();
    }

    public function update(int $id, int $companyId, array $d): void
    {
        $d['id'] = $id;
        $d['c']  = $companyId;
        $this->db->prepare(
            'UPDATE cameras SET
                camera_ip = :camera_ip, name = :name, channel_no = :channel_no,
                stream_type = :stream_type, stream_name = :stream_name,
                rtsp_url = :rtsp_url, location = :location, enabled = :enabled
             WHERE id = :id AND company_id = :c'
        )->execute($d);
    }

    public function delete(int $id, int $companyId): void
    {
        $s = $this->db->prepare('DELETE FROM cameras WHERE id = :id AND company_id = :c');
        $s->execute(['id' => $id, 'c' => $companyId]);
    }

    public function countByCompany(int $companyId): int
    {
        $s = $this->db->prepare('SELECT COUNT(*) FROM cameras WHERE company_id = :c');
        $s->execute(['c' => $companyId]);
        return (int) $s->fetchColumn();
    }
}
