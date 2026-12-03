<?php
declare(strict_types=1);

namespace App\Models;

final class Dvr extends Model
{
    private const COLS = 'id, company_id, name, brand, location, public_ip, local_ip,
        rtsp_port, http_port, site_scheme, stream_host, stream_port, stream_scheme,
        username, channels, notes, enabled, created_at';

    public function list(int $companyId, string $q = ''): array
    {
        $sql    = 'SELECT ' . self::COLS . ' FROM dvrs WHERE company_id = :c';
        $params = ['c' => $companyId];
        if ($q !== '') {
            $sql .= ' AND (name LIKE :q OR location LIKE :q OR public_ip LIKE :q)';
            $params['q'] = "%{$q}%";
        }
        $sql .= ' ORDER BY location, name';
        $s = $this->db->prepare($sql);
        $s->execute($params);
        return $s->fetchAll();
    }

    public function find(int $id, int $companyId): ?array
    {
        $s = $this->db->prepare('SELECT ' . self::COLS . ' FROM dvrs WHERE id = :id AND company_id = :c LIMIT 1');
        $s->execute(['id' => $id, 'c' => $companyId]);
        return $s->fetch() ?: null;
    }

    /** Includes the encrypted password — internal use only, never returned to the UI. */
    public function findWithSecret(int $id, int $companyId): ?array
    {
        $s = $this->db->prepare('SELECT * FROM dvrs WHERE id = :id AND company_id = :c LIMIT 1');
        $s->execute(['id' => $id, 'c' => $companyId]);
        return $s->fetch() ?: null;
    }

    public function create(array $d): int
    {
        $s = $this->db->prepare(
            'INSERT INTO dvrs
             (company_id, name, brand, location, public_ip, local_ip, rtsp_port, http_port,
              site_scheme, stream_host, stream_port, stream_scheme,
              username, password_enc, channels, notes, enabled)
             VALUES
             (:company_id, :name, :brand, :location, :public_ip, :local_ip, :rtsp_port, :http_port,
              :site_scheme, :stream_host, :stream_port, :stream_scheme,
              :username, :password_enc, :channels, :notes, :enabled)'
        );
        $s->execute($d);
        return (int) $this->db->lastInsertId();
    }

    public function update(int $id, int $companyId, array $d): void
    {
        $sql = 'UPDATE dvrs SET
                    name = :name, brand = :brand, location = :location,
                    public_ip = :public_ip, local_ip = :local_ip,
                    rtsp_port = :rtsp_port, http_port = :http_port,
                    site_scheme = :site_scheme,
                    stream_host = :stream_host, stream_port = :stream_port,
                    stream_scheme = :stream_scheme, username = :username,
                    channels = :channels, notes = :notes, enabled = :enabled';
        if (array_key_exists('password_enc', $d)) {
            $sql .= ', password_enc = :password_enc';
        }
        $sql .= ' WHERE id = :id AND company_id = :c';
        $d['id'] = $id;
        $d['c']  = $companyId;
        $this->db->prepare($sql)->execute($d);
    }

    public function delete(int $id, int $companyId): void
    {
        $s = $this->db->prepare('DELETE FROM dvrs WHERE id = :id AND company_id = :c');
        $s->execute(['id' => $id, 'c' => $companyId]);
    }
}
