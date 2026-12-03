<?php
declare(strict_types=1);

namespace App\Controllers;

use App\Core\Response;
use App\Core\Auth;
use App\Config\Database;
use App\Models\EventLog;

final class DashboardController extends Controller
{
    public function index(): void
    {
        Auth::requireUser($this->me);
        $db  = Database::pdo();
        $cid = $this->companyId();

        $count = function (string $sql) use ($db, $cid): int {
            $s = $db->prepare($sql);
            $s->execute(['c' => $cid]);
            return (int) $s->fetchColumn();
        };

        $locations = $db->prepare(
            'SELECT d.location, COUNT(c.id) AS cameras
             FROM dvrs d LEFT JOIN cameras c ON c.dvr_id = d.id
             WHERE d.company_id = :c
             GROUP BY d.location ORDER BY d.location'
        );
        $locations->execute(['c' => $cid]);

        Response::ok([
            'dvrs'            => $count('SELECT COUNT(*) FROM dvrs WHERE company_id = :c'),
            'cameras'         => $count('SELECT COUNT(*) FROM cameras WHERE company_id = :c'),
            'cameras_enabled' => $count('SELECT COUNT(*) FROM cameras WHERE company_id = :c AND enabled = 1'),
            'users'           => $count('SELECT COUNT(*) FROM users WHERE company_id = :c'),
            'locations'       => $locations->fetchAll(),
            'recent'          => (new EventLog())->recent($cid, 10),
        ]);
    }
}
