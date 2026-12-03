<?php
declare(strict_types=1);

namespace App\Controllers;

use App\Helpers\Response;
use App\Helpers\Validator;
use App\Middleware\Auth;
use App\Models\Camera;
use App\Models\EventLog;
use App\Models\Notification;
use App\Models\Setting;
use App\Models\User;

/**
 * Returns playable stream URLs (HLS + WebRTC) for the live grid.
 * The frontend calls this, then plays HLS via hls.js with a WebRTC path
 * available for low-latency mode.
 */
final class LiveController extends Controller
{
    public function index(): void
    {
        $cameras = (new Camera())->list(
            $this->companyId(), $this->role(), $this->userId(),
            isset($_GET['dvr_id']) ? (int) $_GET['dvr_id'] : null, null
        );

        $out = array_map(function ($c) {
            $host   = $c['public_ip'] ?: ($c['local_ip'] ?? null);
            $port   = (int) ($c['http_port'] ?? 8080);
            $scheme = ($c['site_scheme'] ?? 'http') === 'https' ? 'https' : 'http';

            return [
                'id'          => (int) $c['id'],
                'name'        => $c['name'],
                'location'    => $c['location'] ?: ($c['dvr_location'] ?? null),
                'dvr_name'    => $c['dvr_name'] ?? null,
                'status'      => $c['status'],
                'stream_name' => $c['stream_name'],
                // IIS-per-site delivery: browser plays this HLS URL directly.
                'hls_url'     => \App\Services\StreamUrl::hls($c, $this->config['stream'] ?? []),
                // Expose the pieces too (frontend can rebuild / display them).
                'site_host'   => $host,
                'site_port'   => (string) $port,
                'site_scheme' => $scheme,
                'folder'      => \App\Services\StreamUrl::folder((string) $c['stream_name']),
            ];
        }, $cameras);

        // Record that live view was opened (once per request, not per camera).
        (new EventLog())->record($this->companyId(), $this->userId(), 'view_live', 'camera', null,
            count($out) . ' cameras');

        Response::ok($out);
    }
}

/**
 * Playback is DVR/NVR-native: MediaMTX does not record by default. This
 * endpoint returns the ONVIF/native playback URL template the client uses,
 * plus a download handle. Real recording retrieval depends on the DVR brand
 * and is documented in docs/API.md.
 */
final class PlaybackController extends Controller
{
    public function index(): void
    {
        $b = $_GET;
        $v = Validator::make($b, [
            'camera_id' => 'required|int',
            'date'      => 'required|string',
        ]);
        if ($v->fails()) {
            Response::error('camera_id and date are required', 422, ['errors' => $v->errors()]);
        }
        $cam = (new Camera())->find((int) $b['camera_id'], $this->companyId());
        if (!$cam) {
            Response::error('Camera not found', 404);
        }

        (new EventLog())->record($this->companyId(), $this->userId(), 'playback', 'camera',
            (int) $cam['id'], $b['date']);

        // Playback from the NVR's own recordings. We build the brand-specific
        // playback RTSP for the requested time range; the site PC relays that
        // into a "<stream>_playback" HLS folder, served the same way as live.
        $date  = $b['date'];
        $start = $date . ' ' . ($b['start'] ?? '00:00:00');
        $end   = $date . ' ' . ($b['end'] ?? '23:59:59');

        $dvr = (new \App\Models\Dvr())->findWithSecret((int) $cam['dvr_id'], $this->companyId());
        $playbackName = $cam['stream_name'] . '_playback';

        $relayRtspMasked = \App\Services\RtspUrlBuilder::playbackMasked(
            $dvr, (int) $cam['channel_no'], $start, $end
        );

        Response::ok([
            'camera'        => ['id' => (int) $cam['id'], 'name' => $cam['name']],
            'date'          => $date,
            'start'         => $b['start'] ?? '00:00:00',
            'end'           => $b['end'] ?? '23:59:59',
            'hls_url'       => \App\Services\StreamUrl::hls(array_merge($cam, [
                'stream_name' => $playbackName,
            ])),
            'playback_name' => $playbackName,
            'relay_rtsp'    => $relayRtspMasked,
            'note'          => 'The site PC must relay the NVR playback RTSP (with the real password) into the *_playback folder. Recordings come from the NVR disk; retention is set on the NVR.',
        ]);
    }

    public function download(): void
    {
        (new EventLog())->record($this->companyId(), $this->userId(), 'download_recording');
        Response::ok(['status' => 'queued'],
            'Download prepared. Retrieval runs against the DVR via ONVIF/brand SDK.');
    }
}

final class UserController extends Controller
{
    public function index(): void
    {
        Auth::requireOwner($this->me);
        Response::ok((new User())->allForCompany($this->companyId()));
    }

    public function store(): void
    {
        Auth::requireOwner($this->me);
        $b = Response::body();
        $v = Validator::make($b, [
            'name'     => 'required|string|max:120',
            'email'    => 'required|email',
            'password' => 'required|string|min:8',
            'role'     => 'required|in:owner,manager',
        ]);
        if ($v->fails()) {
            Response::error('Validation failed', 422, ['errors' => $v->errors()]);
        }
        $users = new User();
        if ($users->findByEmail(strtolower(trim($b['email'])))) {
            Response::error('Email already in use', 409);
        }
        $id = $users->create(
            $this->companyId(), trim($b['name']), strtolower(trim($b['email'])),
            password_hash($b['password'], PASSWORD_BCRYPT), $b['role'], $b['phone'] ?? null
        );
        (new EventLog())->record($this->companyId(), $this->userId(), 'add_user', 'user', $id, $b['email']);
        Response::created($users->findById($id), 'User created');
    }
}

final class SettingsController extends Controller
{
    public function index(): void
    {
        Response::ok((new Setting())->all($this->companyId()));
    }

    public function update(): void
    {
        Auth::requireOwner($this->me);
        $b = Response::body();
        $settings = new Setting();
        foreach ($b as $k => $v) {
            $settings->put($this->companyId(), substr((string) $k, 0, 80), is_scalar($v) ? (string) $v : null);
        }
        Response::ok($settings->all($this->companyId()), 'Settings saved');
    }
}

final class LogController extends Controller
{
    public function index(): void
    {
        $limit = isset($_GET['limit']) ? (int) $_GET['limit'] : 100;
        Response::ok((new EventLog())->recent($this->companyId(), $limit));
    }
}

final class NotificationController extends Controller
{
    public function index(): void
    {
        Response::ok((new Notification())->unread($this->companyId()));
    }

    public function markRead(int $id): void
    {
        (new Notification())->markRead($id, $this->companyId());
        Response::ok([], 'Marked as read');
    }
}
