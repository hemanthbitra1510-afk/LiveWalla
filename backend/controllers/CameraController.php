<?php
declare(strict_types=1);

namespace App\Controllers;

use App\Core\Response;
use App\Core\Validator;
use App\Core\Auth;
use App\Models\Camera;
use App\Models\Dvr;
use App\Models\EventLog;
use App\Services\RtspUrlBuilder;
use App\Services\StreamUrl;

final class CameraController extends Controller
{
    private Camera $cameras;
    private Dvr $dvrs;

    public function __construct(array $config)
    {
        parent::__construct($config);
        Auth::requireUser($this->me);
        $this->cameras = new Camera();
        $this->dvrs    = new Dvr();
    }

    /** Adds the playable HLS URL and the folder name the site PC must use. */
    private function decorate(array $cam): array
    {
        $cam['hls_url']  = StreamUrl::hls($cam, $this->config['stream'] ?? []);
        $cam['folder']   = StreamUrl::folder($cam);
        $cam['location'] = $cam['location'] ?: $cam['dvr_location'];
        return $cam;
    }

    public function index(): void
    {
        $dvrId = isset($_GET['dvr_id']) && $_GET['dvr_id'] !== '' ? (int) $_GET['dvr_id'] : null;
        $q     = trim((string) ($_GET['q'] ?? ''));
        $rows  = array_map([$this, 'decorate'], $this->cameras->list($this->companyId(), $dvrId, $q));
        Response::ok($rows);
    }

    public function show(string $id): void
    {
        $cam = $this->cameras->find((int) $id, $this->companyId());
        if ($cam === null) {
            Response::error('Camera not found', 404);
        }
        Response::ok($this->decorate($cam));
    }

    public function store(): void
    {
        Auth::requireManager($this->me);
        $b = Response::body();
        $v = Validator::make($b, [
            'dvr_id'      => 'required|int',
            'name'        => 'required|string|max:120',
            'channel_no'  => 'required|int',
            'stream_type' => 'required|in:main,sub',
        ]);
        if ($v->fails()) {
            Response::error('Please check the highlighted fields', 422, ['errors' => $v->errors()]);
        }

        $dvr = $this->dvrs->findWithSecret((int) $b['dvr_id'], $this->companyId());
        if ($dvr === null) {
            Response::error('Recorder not found', 404);
        }

        $cameraIp = trim((string) ($b['camera_ip'] ?? ''));
        $camName  = trim((string) $b['name']);

        // Within one company a camera name and a camera IP must each be unique,
        // so two cameras at the same site can always be told apart.
        if ($this->cameras->fieldTaken($this->companyId(), 'name', $camName)) {
            Response::error(
                "You already have a camera called \"{$camName}\". Please use a different name.",
                422,
                ['field' => 'name']
            );
        }
        if ($cameraIp !== '' && $this->cameras->fieldTaken($this->companyId(), 'camera_ip', $cameraIp)) {
            Response::error(
                "A camera with the address {$cameraIp} is already set up.",
                422,
                ['field' => 'camera_ip']
            );
        }

        // Auto-generate a stream name when none is supplied.
        $streamName = trim((string) ($b['stream_name'] ?? ''));
        if ($streamName === '') {
            $loc  = preg_replace('/[^a-z0-9]/', '', strtolower((string) $dvr['location'])) ?: 'site';
            $base = $loc . '_cam';
            // Take the next free number rather than assuming the channel is unused.
            $n = (int) $b['channel_no'];
            while ($this->cameras->fieldTaken($this->companyId(), 'stream_name', $base . $n)) {
                $n++;
            }
            $streamName = $base . $n;
        }
        $streamName = StreamUrl::safeName($streamName);

        if ($this->cameras->streamNameExists($this->companyId(), $streamName)) {
            Response::error(
                "The stream name \"{$streamName}\" is already used by another camera. Please choose a different one.",
                422,
                ['field' => 'stream_name']
            );
        }

        $id = $this->cameras->create([
            'company_id'  => $this->companyId(),
            'dvr_id'      => (int) $b['dvr_id'],
            'camera_ip'   => $cameraIp ?: null,
            'name'        => $camName,
            'channel_no'  => (int) $b['channel_no'],
            'stream_type' => $b['stream_type'],
            'stream_name' => $streamName,
            'rtsp_url'    => RtspUrlBuilder::buildMasked($dvr, (int) $b['channel_no'], $b['stream_type'], $cameraIp),
            'location'    => trim((string) ($b['location'] ?? '')) ?: null,
            'enabled'     => (int) ($b['enabled'] ?? 1),
        ]);

        (new EventLog())->record($this->companyId(), $this->userId(), 'add_camera', 'camera', $id, $camName);
        Response::created($this->decorate($this->cameras->find($id, $this->companyId())), 'Camera added');
    }

    public function update(string $id): void
    {
        Auth::requireManager($this->me);
        $id  = (int) $id;
        $cam = $this->cameras->find($id, $this->companyId());
        if ($cam === null) {
            Response::error('Camera not found', 404);
        }
        $b = Response::body();
        $v = Validator::make($b, [
            'name'        => 'required|string|max:120',
            'channel_no'  => 'required|int',
            'stream_type' => 'required|in:main,sub',
        ]);
        if ($v->fails()) {
            Response::error('Please check the highlighted fields', 422, ['errors' => $v->errors()]);
        }

        $cameraIp = trim((string) ($b['camera_ip'] ?? ($cam['camera_ip'] ?? '')));
        $camName  = trim((string) $b['name']);

        if ($this->cameras->fieldTaken($this->companyId(), 'name', $camName, $id)) {
            Response::error(
                "Another camera is already called \"{$camName}\". Please use a different name.",
                422,
                ['field' => 'name']
            );
        }
        if ($cameraIp !== '' && $this->cameras->fieldTaken($this->companyId(), 'camera_ip', $cameraIp, $id)) {
            Response::error(
                "Another camera already uses the address {$cameraIp}.",
                422,
                ['field' => 'camera_ip']
            );
        }

        $streamName = StreamUrl::safeName(trim((string) ($b['stream_name'] ?? $cam['stream_name'])));
        if ($this->cameras->streamNameExists($this->companyId(), $streamName, $id)) {
            Response::error(
                "The stream name \"{$streamName}\" is already used by another camera. Please choose a different one.",
                422,
                ['field' => 'stream_name']
            );
        }

        $dvr = $this->dvrs->findWithSecret((int) $cam['dvr_id'], $this->companyId());

        $this->cameras->update($id, $this->companyId(), [
            'camera_ip'   => $cameraIp ?: null,
            'name'        => $camName,
            'channel_no'  => (int) $b['channel_no'],
            'stream_type' => $b['stream_type'],
            'stream_name' => $streamName,
            'rtsp_url'    => RtspUrlBuilder::buildMasked($dvr, (int) $b['channel_no'], $b['stream_type'], $cameraIp),
            'location'    => trim((string) ($b['location'] ?? '')) ?: null,
            'enabled'     => (int) ($b['enabled'] ?? 1),
        ]);

        (new EventLog())->record($this->companyId(), $this->userId(), 'edit_camera', 'camera', $id, $camName);
        Response::ok($this->decorate($this->cameras->find($id, $this->companyId())), 'Camera updated');
    }

    public function destroy(string $id): void
    {
        Auth::requireOwner($this->me);
        $id  = (int) $id;
        $cam = $this->cameras->find($id, $this->companyId());
        if ($cam === null) {
            Response::error('Camera not found', 404);
        }
        $this->cameras->delete($id, $this->companyId());
        (new EventLog())->record($this->companyId(), $this->userId(), 'delete_camera', 'camera', $id, $cam['name']);
        Response::ok(null, 'Camera deleted');
    }

    /**
     * Everything the site PC needs to stream this camera:
     * the real RTSP URL, the folder to write into, and a ready ffmpeg command.
     * Owner-only, since it exposes the recorder password.
     */
    public function setup(string $id): void
    {
        Auth::requireOwner($this->me);
        $cam = $this->cameras->find((int) $id, $this->companyId());
        if ($cam === null) {
            Response::error('Camera not found', 404);
        }
        $dvr  = $this->dvrs->findWithSecret((int) $cam['dvr_id'], $this->companyId());
        $pass = \App\Helpers\Crypto::decrypt((string) $dvr['password_enc'], $this->config['crypto']['key']);
        $rtsp = RtspUrlBuilder::build($dvr, (int) $cam['channel_no'], $cam['stream_type'], $pass, $cam['camera_ip'] ?? null);

        Response::ok([
            'stream_name' => $cam['stream_name'],
            'folder'      => StreamUrl::folder($cam),
            'rtsp_url'    => $rtsp,
            'hls_url'     => StreamUrl::hls($cam, $this->config['stream'] ?? []),
            'http_port'   => (int) $cam['http_port'],
        ]);
    }
}
