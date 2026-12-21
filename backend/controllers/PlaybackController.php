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
 *
 * NorisVue on the site PC also records each camera to its own disk, keeping
 * the days chosen, and plays a request from there when it has that moment:
 *
 *   POST /playback/recordings — the PC reports, every minute, which times it
 *                               holds for each camera (camera_recordings)
 *   GET  /playback/recordings — the Playback page reads them for its timeline
 */
final class PlaybackController extends Controller
{
    /** A PC that has not reported for this long is shown as off-line. */
    private const PC_ONLINE_S = 180;
    /** The most spans kept for one camera: plenty for 30 days of gaps. */
    private const MAX_SPANS   = 5000;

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
            'note'    => 'Played from the site PC\'s recordings, or from the recorder '
                       . 'when the PC has none for that moment.',
        ]);
    }

    /**
     * POST /playback/recordings
     *   { cameras: [{ stream, keep_days, spans: [[start, end], ...], files, bytes, recording }] }
     *
     * NorisVue on the site PC reports what it holds for each camera it
     * records. Times are the PC's own clock, 'Y-m-d H:i:s'; each report
     * replaces the camera's last. A stream this company has no camera for is
     * skipped and named in `unknown`.
     */
    public function report(): void
    {
        Auth::requireUser($this->me);
        $list = Response::body()['cameras'] ?? null;
        if (!is_array($list) || count($list) > 500) {
            Response::error('cameras must be a list of at most 500', 422);
        }

        $saved   = 0;
        $unknown = [];
        try {
            $pdo  = \App\Config\Database::pdo();
            $find = $pdo->prepare(
                'SELECT id FROM cameras WHERE company_id = :c AND stream_name = :s LIMIT 1'
            );
            $save = $pdo->prepare(
                'INSERT INTO camera_recordings
                   (camera_id, company_id, keep_days, oldest_at, newest_at, spans,
                    files, bytes, recording, reported_at)
                 VALUES (:cam, :c, :keep, :oldest, :newest, :spans, :files, :bytes, :rec, NOW())
                 ON DUPLICATE KEY UPDATE
                   company_id = VALUES(company_id), keep_days = VALUES(keep_days),
                   oldest_at = VALUES(oldest_at), newest_at = VALUES(newest_at),
                   spans = VALUES(spans), files = VALUES(files), bytes = VALUES(bytes),
                   recording = VALUES(recording), reported_at = NOW()'
            );
            foreach ($list as $r) {
                if (!is_array($r)) {
                    continue;
                }
                $stream = substr(trim((string) ($r['stream'] ?? '')), 0, 140);
                if ($stream === '') {
                    continue;
                }
                $find->execute(['c' => $this->companyId(), 's' => $stream]);
                $camId = $find->fetchColumn();
                $find->closeCursor();
                if (!$camId) {
                    $unknown[] = $stream;
                    continue;
                }
                $spans  = self::cleanSpans($r['spans'] ?? []);
                $newest = null;
                foreach ($spans as [, $end]) {
                    $newest = ($newest === null || $end > $newest) ? $end : $newest;
                }
                $save->execute([
                    'cam'    => (int) $camId,
                    'c'      => $this->companyId(),
                    'keep'   => max(0, min(3650, (int) ($r['keep_days'] ?? 0))),
                    'oldest' => $spans[0][0] ?? null,
                    'newest' => $newest,
                    'spans'  => json_encode($spans),
                    'files'  => max(0, (int) ($r['files'] ?? 0)),
                    'bytes'  => max(0, (int) ($r['bytes'] ?? 0)),
                    'rec'    => empty($r['recording']) ? 0 : 1,
                ]);
                $saved++;
            }
        } catch (\PDOException $e) {
            self::needsTable($e);
        }
        Response::ok(['saved' => $saved, 'unknown' => $unknown]);
    }

    /**
     * GET /playback/recordings — for each camera a site PC records: the days
     * it keeps, the spans of time it holds (the PC's clock), and whether the
     * PC is reporting right now. How long ago it reported is worked out on
     * the database's clock alone, so no time zone can skew it.
     */
    public function recordings(): void
    {
        Auth::requireUser($this->me);
        try {
            $stmt = \App\Config\Database::pdo()->prepare(
                'SELECT camera_id, keep_days, oldest_at, newest_at, spans, files, bytes,
                        recording, TIMESTAMPDIFF(SECOND, reported_at, NOW()) AS ago
                 FROM camera_recordings WHERE company_id = :c'
            );
            $stmt->execute(['c' => $this->companyId()]);
            $rows = $stmt->fetchAll();
        } catch (\PDOException $e) {
            self::needsTable($e);
        }

        $out = [];
        foreach ($rows as $r) {
            $ago    = max(0, (int) $r['ago']);
            $online = $ago < self::PC_ONLINE_S;
            $spans  = json_decode((string) $r['spans'], true);
            $out[] = [
                'camera_id'      => (int) $r['camera_id'],
                'keep_days'      => (int) $r['keep_days'],
                'oldest'         => $r['oldest_at'],
                'newest'         => $r['newest_at'],
                'spans'          => is_array($spans) ? $spans : [],
                'files'          => (int) $r['files'],
                'bytes'          => (int) $r['bytes'],
                'recording'      => $online && (int) $r['recording'] === 1,
                'online'         => $online,
                'reported_ago_s' => $ago,
            ];
        }
        Response::ok($out);
    }

    /** [[start, end], ...] as 'Y-m-d H:i:s', oldest first; anything else is dropped. */
    private static function cleanSpans(mixed $spans): array
    {
        $out = [];
        foreach (is_array($spans) ? $spans : [] as $s) {
            if (!is_array($s) || count($s) < 2) {
                continue;
            }
            $a = self::stamp($s[0] ?? null);
            $z = self::stamp($s[1] ?? null);
            if ($a === null || $z === null || $z < $a) {
                continue;
            }
            $out[] = [$a, $z];
            if (count($out) >= self::MAX_SPANS) {
                break;
            }
        }
        // 'Y-m-d H:i:s' sorts as text in time order.
        usort($out, static fn (array $x, array $y): int => strcmp($x[0], $y[0]));
        return $out;
    }

    /** $v if it is exactly 'Y-m-d H:i:s', else null. Taken as is: no time zone. */
    private static function stamp(mixed $v): ?string
    {
        $v = is_string($v) ? trim($v) : '';
        $d = \DateTime::createFromFormat('!Y-m-d H:i:s', $v);
        return ($d !== false && $d->format('Y-m-d H:i:s') === $v) ? $v : null;
    }

    /** A missing camera_recordings table means the database update was not run. */
    private static function needsTable(\PDOException $e): never
    {
        if (str_contains($e->getMessage(), 'camera_recordings')) {
            Response::error('Playback recordings need a database update: run '
                . 'backend/database/migration_recordings.sql in phpMyAdmin.', 503);
        }
        throw $e;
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
