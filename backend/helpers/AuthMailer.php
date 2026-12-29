<?php
declare(strict_types=1);

namespace App\Helpers;

/**
 * Sends the "verify your email" and "reset your password" messages through
 * the Noris mail API (VerifyEmail.php). The API writes the email itself and
 * puts the link in it from the page address and token given here.
 */
final class AuthMailer
{
    public function __construct(private array $config)
    {
    }

    public function verification(string $email, string $name, string $company, string $contact, string $token, int $ttlMinutes): bool
    {
        return $this->send([
            'SenderEmail' => $email,
            'SenderName'  => $name,
            'Company'     => $company,
            'Contact'     => $contact,
            'Mode'        => 'verify',
            'ExpiryMins'  => (string) $ttlMinutes,
            'VerifyURL'   => $this->page('/verify-email'),
            'Token'       => $token,
        ]);
    }

    public function passwordReset(string $email, string $name, string $company, string $contact, string $token, int $ttlMinutes): bool
    {
        return $this->send([
            'SenderEmail' => $email,
            'SenderName'  => $name,
            'Company'     => $company,
            'Contact'     => $contact,
            'Mode'        => 'reset',
            'ExpiryMins'  => (string) $ttlMinutes,
            'ResetURL'    => $this->page('/reset-password'),
            'Token'       => $token,
        ]);
    }

    /** Always our own configured address, never one taken from the request. */
    private function page(string $path): string
    {
        return rtrim((string) $this->config['app']['url'], '/') . $path;
    }

    /** True only when the API says the email was sent. */
    private function send(array $payload): bool
    {
        $m = $this->config['auth_mail'];
        $payload += ['Product' => $m['product']];

        $ch = curl_init($m['url']);
        curl_setopt_array($ch, [
            CURLOPT_POST           => true,
            CURLOPT_POSTFIELDS     => json_encode($payload, JSON_UNESCAPED_SLASHES | JSON_INVALID_UTF8_SUBSTITUTE),
            CURLOPT_HTTPHEADER     => ['Content-Type: application/json', 'Accept: application/json'],
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_CONNECTTIMEOUT => 10,
            CURLOPT_TIMEOUT        => 25,
        ]);
        $raw  = curl_exec($ch);
        $code = (int) curl_getinfo($ch, CURLINFO_RESPONSE_CODE);
        $err  = curl_error($ch);

        $res = is_string($raw) ? json_decode($raw, true) : null;
        if ($code === 200 && is_array($res) && ($res['success'] ?? false) === true) {
            return true;
        }
        // The token is deliberately left out of the log.
        Logger::error('Auth email not sent', [
            'mode' => $payload['Mode'],
            'http' => $code,
            'err'  => $err !== '' ? $err : (is_array($res) ? ($res['message'] ?? '') : 'unexpected reply'),
        ]);
        return false;
    }
}
