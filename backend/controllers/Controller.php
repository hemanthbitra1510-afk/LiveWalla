<?php
declare(strict_types=1);

namespace App\Controllers;

use App\Core\Auth;

abstract class Controller
{
    protected array $config;
    protected ?array $me;

    public function __construct(array $config)
    {
        $this->config = $config;
        $this->me     = Auth::user($config);
    }

    protected function companyId(): int
    {
        return (int) ($this->me['cid'] ?? 0);
    }

    protected function userId(): ?int
    {
        return isset($this->me['sub']) ? (int) $this->me['sub'] : null;
    }
}
