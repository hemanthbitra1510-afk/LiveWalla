<?php
declare(strict_types=1);

namespace App\Controllers;

use App\Core\Response;
use App\Core\Auth;
use App\Models\Camera;
use App\Models\Dvr;
use App\Helpers\Crypto;
use App\Services\PlaybackUrlBuilder;
use App\Services\StreamUrl;

/**
 * Playback straight from the recorder — no storage on the PC.
 *
 * The flow is identical to live view, only the RTSP URL carries a time:
 *
 *   app picks a time
 *     -> POST /playback/start  builds the recorder's playback RTSP URL
 *     -> a job is queued for the on-site relay
 *     -> the relay runs ffmpeg to pull that RTSP and serve it as HLS
 *        (delete-segments, exactly like live — nothing is kept)
 *     -> the app plays the HLS
 *
 *   GET /playback/jobs  — the relay polls this for work
 *   POST /playback/stop — end a playback early and free the relay
 */
final class PlaybackController extends Controller
{
    /** POST /playback/start  { camera_id, at, duration? } */
    public function start(): void
    {
        Auth::requireUser($this->me);

        $b   = Response::body();
        $cid = (int) ($b['camera_id'] ?? 0);
        $at  = trim((string) ($b['at'] ?? ''));
        $dur = (int) ($b['duration'] ?? 300);

        if ($cid <= 0 || $at === '' || strtotime($at) === false) {
            Response::error('camera_id and a valid time (at) are required', 422);
        }
        $dur = max(30, min(3600, $dur));

        $cam = (new Camera())->find($cid, $this->companyId());
        if (!$cam) {
            Response::error('Camera not found', 404);
        }

        $dvr = (new Dvr())->findWithSecret((int) $cam['dvr_id'], $this->companyId());
        if (!$dvr) {
            Response::error('Recorder not found', 404);
        }

        // Decrypt the recorder password for the relay's RTSP pull.
        $pass = '';
        if (!empty($dvr['password_enc'])) {
            $pass = Crypto::decrypt((string) $dvr['password_enc'], $this->config['crypto']['key']);
        }

        $rtsp = PlaybackUrlBuilder::build(
            $dvr,
            (int) $cam['channel_no'],
            (string) $cam['stream_type'],
            $at,
            $dur,
            $pass,
            $cam['camera_ip'] ?? null
        );

        // Playback is published under a separate name so it never disturbs live.
        $pbName = StreamUrl::safeName((string) $cam['stream_name']) . '_pb';

        $jobId = $this->queueJob([
            'company_id'  => $this->companyId(),
            'camera_id'   => $cid,
            'dvr_id'      => (int) $cam['dvr_id'],
            'stream_name' => $pbName,
            'rtsp_url'    => $rtsp,
            'start_at'    => date('Y-m-d H:i:s', strtotime($at)),
            'duration'    => $dur,
        ]);

        // Same host logic as live — LAN, public IP, or the VPS stream host.
        $hls = StreamUrl::hls(
            array_merge($cam, ['stream_name' => $pbName]),
            $this->config['stream'] ?? []
        );

        Response::ok([
            'job_id'  => $jobId,
            'hls_url' => $hls,
            'stream'  => $pbName,
            'note'    => 'Footage is streamed from the recorder and not stored. '
                       . 'If the recorder ignores the requested time it will play live instead.',
        ]);
    }

    /** GET /playback/jobs — relay pulls pending jobs and marks them running. */
    public function jobs(): void
    {
        Auth::requireUser($this->me);
        $pdo = \App\Config\Database::pdo();

        $stmt = $pdo->prepare(
            'SELECT id, camera_id, dvr_id, stream_name, rtsp_url, start_at, duration
             FROM playback_jobs
             WHERE company_id = :c AND status = "pending"
             ORDER BY created_at ASC LIMIT 20'
        );
        $stmt->execute(['c' => $this->companyId()]);
        $rows = $stmt->fetchAll();

        if ($rows) {
            $ids = implode(',', array_map(static fn ($r) => (int) $r['id'], $rows));
            $pdo->exec("UPDATE playback_jobs SET status='running', started_at=NOW() WHERE id IN ($ids)");
        }
        Response::ok($rows);
    }

    /** POST /playback/stop { stream } — relay stops ffmpeg for that stream. */
    public function stop(): void
    {
        Auth::requireUser($this->me);
        $b  = Response::body();
        $sn = StreamUrl::safeName((string) ($b['stream'] ?? ''));
        if ($sn === 'stream') {
            Response::error('stream is required', 422);
        }
        $pdo = \App\Config\Database::pdo();
        $stmt = $pdo->prepare(
            'UPDATE playback_jobs SET status="done"
             WHERE company_id = :c AND stream_name = :s AND status IN ("pending","running")'
        );
        $stmt->execute(['c' => $this->companyId(), 's' => $sn]);
        Response::ok(['stopped' => $sn]);
    }

    private function queueJob(array $j): int
    {
        $pdo = \App\Config\Database::pdo();

        // Reuse an existing pending/running job for the same stream if the user
        // re-requests, so we don't pile up ffmpeg processes.
        $find = $pdo->prepare(
            'SELECT id FROM playback_jobs
             WHERE company_id = :c AND stream_name = :s AND status IN ("pending","running")
             ORDER BY id DESC LIMIT 1'
        );
        $find->execute(['c' => $j['company_id'], 's' => $j['stream_name']]);
        $existing = $find->fetchColumn();

        if ($existing) {
            // Replace its target time with the new request.
            $upd = $pdo->prepare(
                'UPDATE playback_jobs
                 SET rtsp_url = :rtsp, start_at = :start, duration = :dur,
                     status = "pending", created_at = NOW(), started_at = NULL
                 WHERE id = :id'
            );
            $upd->execute([
                'rtsp'  => $j['rtsp_url'],
                'start' => $j['start_at'],
                'dur'   => $j['duration'],
                'id'    => (int) $existing,
            ]);
            return (int) $existing;
        }

        $ins = $pdo->prepare(
            'INSERT INTO playback_jobs
               (company_id, camera_id, dvr_id, stream_name, rtsp_url, start_at, duration, status, created_at)
             VALUES
               (:c, :cam, :dvr, :sn, :rtsp, :start, :dur, "pending", NOW())'
        );
        $ins->execute([
            'c'     => $j['company_id'],
            'cam'   => $j['camera_id'],
            'dvr'   => $j['dvr_id'],
            'sn'    => $j['stream_name'],
            'rtsp'  => $j['rtsp_url'],
            'start' => $j['start_at'],
            'dur'   => $j['duration'],
        ]);
        return (int) $pdo->lastInsertId();
    }
}
