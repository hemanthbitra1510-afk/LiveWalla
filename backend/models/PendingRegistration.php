<?php
declare(strict_types=1);

namespace App\Models;

/**
 * Sign-ups waiting for their email to be confirmed. The company and its
 * owner are only created once the emailed link is opened.
 */
final class PendingRegistration extends Model
{
    /** Saves a sign-up. Registering the same email again replaces the older one. */
    public function store(array $d, string $token, int $ttl): void
    {
        // Clear out sign-ups that were never confirmed.
        $this->db->exec('DELETE FROM pending_registrations WHERE expires_at < DATE_SUB(NOW(), INTERVAL 7 DAY)');

        $s = $this->db->prepare(
            'INSERT INTO pending_registrations (company, name, email, contact, password_hash, token_hash, expires_at)
             VALUES (:company, :name, :email, :contact, :ph, :t, DATE_ADD(NOW(), INTERVAL :ttl SECOND))
             ON DUPLICATE KEY UPDATE
                company = VALUES(company), name = VALUES(name), contact = VALUES(contact),
                password_hash = VALUES(password_hash), token_hash = VALUES(token_hash),
                expires_at = VALUES(expires_at)'
        );
        $s->execute([
            'company' => trim($d['company']),
            'name'    => trim($d['name']),
            'email'   => strtolower(trim($d['email'])),
            'contact' => $d['contact'],
            'ph'      => password_hash($d['password'], PASSWORD_DEFAULT),
            't'       => hash('sha256', $token),
            'ttl'     => $ttl,
        ]);
    }

    public function findByEmail(string $email): ?array
    {
        $s = $this->db->prepare('SELECT * FROM pending_registrations WHERE email = :e LIMIT 1');
        $s->execute(['e' => strtolower(trim($email))]);
        return $s->fetch() ?: null;
    }

    /**
     * Redeems a link: creates the company and its owner together and removes
     * the pending row. Returns the new user's id, or null for a stale link.
     */
    public function confirm(string $token): ?int
    {
        $this->db->beginTransaction();
        try {
            // Locked, so opening the link twice at once makes one account.
            $s = $this->db->prepare(
                'SELECT * FROM pending_registrations
                 WHERE token_hash = :t AND expires_at > NOW() LIMIT 1 FOR UPDATE'
            );
            $s->execute(['t' => hash('sha256', $token)]);
            $row = $s->fetch();
            if (!$row) {
                $this->db->rollBack();
                return null;
            }

            $userId = null;
            $users  = new User();
            // The address may have been added by a company owner meanwhile.
            if (!$users->emailExists($row['email'])) {
                $companyId = (new Company())->create($row['company']);
                $userId    = $users->create([
                    'company_id'    => $companyId,
                    'name'          => $row['name'],
                    'email'         => $row['email'],
                    'password_hash' => $row['password_hash'],
                    'role'          => 'owner',
                ]);
                $users->setContact($userId, $row['contact']);
            }
            $this->db->prepare('DELETE FROM pending_registrations WHERE id = :id')->execute(['id' => $row['id']]);
            $this->db->commit();
            return $userId;
        } catch (\Throwable $e) {
            if ($this->db->inTransaction()) {
                $this->db->rollBack();
            }
            throw $e;
        }
    }
}
