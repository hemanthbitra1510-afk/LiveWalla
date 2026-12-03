<?php
declare(strict_types=1);

namespace App\Controllers;

use App\Core\Response;
use App\Core\Auth;
use App\Models\Camera;
use App\Services\StreamUrl;

final class LiveController extends Controller
{
    public function index(): void
    {
        Auth::requireUser($this->me);
        $rows = (new Camera())->list($this->companyId());

        $out = [];
        foreach ($rows as $cam) {
            if ((int) $cam['enabled'] !== 1) {
                continue;
            }
            $out[] = [
                'id'          => (int) $cam['id'],
                'name'        => $cam['name'],
                'location'    => $cam['location'] ?: $cam['dvr_location'],
                'stream_name' => $cam['stream_name'],
                'hls_url'     => StreamUrl::hls($cam, $this->config['stream'] ?? []),
            ];
        }
        Response::ok($out);
    }
}
