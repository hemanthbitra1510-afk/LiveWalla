<?php
declare(strict_types=1);

namespace App\Controllers;

use App\Models\PlaybackJob;
use App\Models\Camera;
use App\Models\Dvr;
use App\Services\RtspUrlBuilder;
use App\Services\StreamUrl;
use App\Core\Response;

/**
 * Playback job queue:
 *  - enqueue(): app asks for a time range -> creates a pending job
 *  - status():  app polls a job until it's ready, then plays hls_url
 *  - claim():   site agent grabs the next pending job for its cameras,
 *               gets the real playback RTSP + target folder to relay
 *  - report():  agent reports ready/error + the hls_url
 */
final class PlaybackJobController extends Controller
{
    private PlaybackJob $jobs;
    private Camera $cameras;
    private Dvr $dvrs;

    public function __construct($cfg)
    {
        parent::__construct($cfg);
        $this->jobs    = new PlaybackJob();
        $this->cameras = new Camera();
        $this->dvrs    = new Dvr();
    }

    /** App -> set/update NVR playback details on an existing DVR. */
    public function setNvr(string $dvrId): void
    {
        \App\Core\Auth::requireOwner($this->me);
        $b = Response::body();
        $dvr = $this->dvrs->findWithSecret((int) $dvrId, $this->companyId());
        if (!$dvr) {
            Response::error('DVR not found', 404);
        }
        $key = $this->config['crypto']['key'];
        $encPass = !empty($b['nvr_pass'])
            ? \App\Helpers\Crypto::encrypt($b['nvr_pass'], $key)
            : ($dvr['nvr_pass_enc'] ?? null);

        $stmt = \App\Config\Database::pdo()->prepare(
            'UPDATE dvrs SET nvr_ip=:ip, nvr_port=:port, nvr_user=:user,
                    nvr_pass_enc=:pass, nvr_brand=:brand
             WHERE id=:id AND company_id=:cid'
        );
        $stmt->execute([
            'ip'    => $b['nvr_ip']    ?? $dvr['nvr_ip'],
            'port'  => (int) ($b['nvr_port'] ?? $dvr['nvr_port'] ?? 554),
            'user'  => $b['nvr_user']  ?? $dvr['nvr_user'] ?? 'admin',
            'pass'  => $encPass,
            'brand' => $b['nvr_brand'] ?? $dvr['nvr_brand'] ?? 'dahua',
            'id'    => (int) $dvrId,
            'cid'   => $this->companyId(),
        ]);
        Response::ok(['updated' => true], 'NVR playback details saved');
    }

    /** App -> enqueue a playback request. */
    public function enqueue(): void
    {
        $b = Response::body();
        $cam = $this->cameras->find((int) ($b['camera_id'] ?? 0), $this->companyId());
        if (!$cam) {
            Response::error('Camera not found', 404);
        }
        $date  = $b['date'] ?? date('Y-m-d');
        $start = $date . ' ' . ($b['start'] ?? '00:00:00');
        $end   = $date . ' ' . ($b['end'] ?? '23:59:59');

        $id = $this->jobs->create([
            'company_id'   => $this->companyId(),
            'camera_id'    => (int) $cam['id'],
            'stream_name'  => $cam['stream_name'] . '_playback',
            'start_time'   => date('Y-m-d H:i:s', strtotime($start)),
            'end_time'     => date('Y-m-d H:i:s', strtotime($end)),
            'requested_by' => $this->userId(),
        ]);
        Response::created(['job_id' => $id, 'status' => 'pending'], 'Playback requested');
    }

    /** App -> poll job status. */
    public function status(string $id): void
    {
        $job = $this->jobs->find((int) $id, $this->companyId());
        if (!$job) {
            Response::error('Job not found', 404);
        }
        Response::ok([
            'job_id'  => (int) $job['id'],
            'status'  => $job['status'],
            'hls_url' => $job['hls_url'],
            'message' => $job['message'],
        ]);
    }

    /** Agent -> claim next pending job for its cameras (pass camera_ids csv). */
    public function claim(): void
    {
        $b = Response::body();
        $ids = array_filter(array_map('intval', explode(',', (string) ($b['camera_ids'] ?? ''))));
        $job = $this->jobs->claimPending($this->companyId(), $ids);
        if (!$job) {
            Response::ok(['job' => null]); // nothing to do
        }
        $cam = $this->cameras->find((int) $job['camera_id'], $this->companyId());
        $dvr = $this->dvrs->findWithSecret((int) $cam['dvr_id'], $this->companyId());

        // Real playback RTSP (with password) for the agent to relay.
        // Use the dedicated NVR password if provided, else the DVR's own.
        $key = $this->config['crypto']['key'];
        if (!empty($dvr['nvr_pass_enc'])) {
            $pass = \App\Helpers\Crypto::decrypt($dvr['nvr_pass_enc'], $key);
        } else {
            $pass = \App\Helpers\Crypto::decrypt($dvr['password_enc'], $key);
        }
        $rtsp = RtspUrlBuilder::playback(
            $dvr, (int) $cam['channel_no'], $pass, $job['start_time'], $job['end_time']
        );

        Response::ok(['job' => [
            'job_id'       => (int) $job['id'],
            'stream_name'  => $job['stream_name'],
            'relay_rtsp'   => $rtsp,
            'site_scheme'  => $dvr['site_scheme'] ?? 'http',
            'public_ip'    => $dvr['public_ip'],
            'http_port'    => (int) ($dvr['http_port'] ?? 8080),
        ]]);
    }

    /** Agent -> report result. */
    public function report(string $id): void
    {
        $b = Response::body();
        $job = $this->jobs->find((int) $id, $this->companyId());
        if (!$job) {
            Response::error('Job not found', 404);
        }
        $status = in_array($b['status'] ?? '', ['ready', 'error', 'done'], true) ? $b['status'] : 'error';
        $this->jobs->setStatus((int) $id, $status, $b['hls_url'] ?? null, $b['message'] ?? null);
        Response::ok(['status' => $status]);
    }
}
