<?php
declare(strict_types=1);

namespace App\Controllers;

use App\Core\Response;
use App\Core\Validator;
use App\Core\Auth;
use App\Helpers\Crypto;
use App\Models\Dvr;
use App\Models\EventLog;

final class DvrController extends Controller
{
    private Dvr $dvrs;

    public function __construct(array $config)
    {
        parent::__construct($config);
        Auth::requireUser($this->me);
        $this->dvrs = new Dvr();
    }

    public function index(): void
    {
        $q = trim((string) ($_GET['q'] ?? ''));
        Response::ok($this->dvrs->list($this->companyId(), $q));
    }

    public function show(string $id): void
    {
        $row = $this->dvrs->find((int) $id, $this->companyId());
        if ($row === null) {
            Response::error('Recorder not found', 404);
        }
        Response::ok($row);
    }

    private function payload(array $b): array
    {
        return [
            'company_id'  => $this->companyId(),
            'name'        => trim($b['name']),
            'brand'       => $b['brand'] ?? 'dahua',
            'location'    => trim((string) ($b['location'] ?? '')),
            'public_ip'   => trim((string) ($b['public_ip'] ?? '')),
            'local_ip'    => trim((string) ($b['local_ip'] ?? '')),
            'rtsp_port'   => (int) ($b['rtsp_port'] ?? 554),
            'http_port'   => (int) ($b['http_port'] ?? 8080),
            'site_scheme' => (($b['site_scheme'] ?? 'http') === 'https') ? 'https' : 'http',
            // Optional streaming server (VPS). Empty = use the site's public_ip
            // (or the global default from config).
            'stream_host'   => trim((string) ($b['stream_host'] ?? '')),
            'stream_port'   => (int) ($b['stream_port'] ?? 8888),
            'stream_scheme' => (($b['stream_scheme'] ?? 'https') === 'http') ? 'http' : 'https',
            'username'    => trim((string) ($b['username'] ?? 'admin')),
            'channels'    => (int) ($b['channels'] ?? 8),
            'notes'       => $b['notes'] ?? null,
            'enabled'     => (int) ($b['enabled'] ?? 1),
        ];
    }

    /** Owners and managers may add and edit sites; only owners may delete. */
    public function store(): void
    {
        Auth::requireManager($this->me);
        $b = Response::body();
        $v = Validator::make($b, [
            'name'     => 'required|string|max:120',
            'location' => 'required|string|max:120',
            'brand'    => 'required|in:dahua,hikvision,cpplus,cpplus_new,uniview,secureye,generic',
        ]);
        if ($v->fails()) {
            Response::error('Please check the highlighted fields', 422, ['errors' => $v->errors()]);
        }

        $d                 = $this->payload($b);
        $d['password_enc'] = Crypto::encrypt((string) ($b['password'] ?? ''), $this->config['crypto']['key']);

        $id = $this->dvrs->create($d);
        (new EventLog())->record($this->companyId(), $this->userId(), 'add_dvr', 'dvr', $id, $d['name']);
        Response::created($this->dvrs->find($id, $this->companyId()), 'Recorder added');
    }

    public function update(string $id): void
    {
        Auth::requireManager($this->me);
        $id  = (int) $id;
        $cur = $this->dvrs->findWithSecret($id, $this->companyId());
        if ($cur === null) {
            Response::error('Recorder not found', 404);
        }
        $b = Response::body();
        $v = Validator::make($b, [
            'name'     => 'required|string|max:120',
            'location' => 'required|string|max:120',
            'brand'    => 'required|in:dahua,hikvision,cpplus,cpplus_new,uniview,secureye,generic',
        ]);
        if ($v->fails()) {
            Response::error('Please check the highlighted fields', 422, ['errors' => $v->errors()]);
        }

        $d = $this->payload($b);
        unset($d['company_id']);
        // Blank password means "keep the existing one".
        if (!empty($b['password'])) {
            $d['password_enc'] = Crypto::encrypt($b['password'], $this->config['crypto']['key']);
        }

        $this->dvrs->update($id, $this->companyId(), $d);
        (new EventLog())->record($this->companyId(), $this->userId(), 'edit_dvr', 'dvr', $id, $d['name']);
        Response::ok($this->dvrs->find($id, $this->companyId()), 'Recorder updated');
    }

    public function destroy(string $id): void
    {
        Auth::requireOwner($this->me);
        $id  = (int) $id;
        $cur = $this->dvrs->find($id, $this->companyId());
        if ($cur === null) {
            Response::error('Recorder not found', 404);
        }
        $this->dvrs->delete($id, $this->companyId());
        (new EventLog())->record($this->companyId(), $this->userId(), 'delete_dvr', 'dvr', $id, $cur['name']);
        Response::ok(null, 'Recorder deleted');
    }
}
