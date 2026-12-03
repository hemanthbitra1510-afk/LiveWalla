<?php
declare(strict_types=1);

namespace App\Helpers;

/**
 * Minimal HTML mail sender built on PHP's mail().
 * Shared hosting (cPanel/Plesk) has this wired to the local MTA already,
 * so no extra library is needed. Configure the from-address in config.php.
 */
final class Mailer
{
    public function __construct(private array $config)
    {
    }

    /** True when the message was handed to the MTA. */
    public function send(string $to, string $subject, string $html): bool
    {
        $m = $this->config['mail'] ?? [];
        if (($m['enabled'] ?? true) === false || !function_exists('mail')) {
            return false;
        }

        $fromMail = $m['from'] ?? ('no-reply@' . ($_SERVER['HTTP_HOST'] ?? 'localhost'));
        $fromName = $m['from_name'] ?? ($this->config['app']['name'] ?? 'NORIS CCTV');
        $encoded  = '=?UTF-8?B?' . base64_encode($fromName) . '?=';

        $headers = [
            'MIME-Version: 1.0',
            'Content-Type: text/html; charset=UTF-8',
            "From: {$encoded} <{$fromMail}>",
            "Reply-To: {$fromMail}",
            'X-Mailer: NORIS-CCTV',
        ];

        $subjectEnc = '=?UTF-8?B?' . base64_encode($subject) . '?=';

        return @mail($to, $subjectEnc, $html, implode("\r\n", $headers), "-f{$fromMail}");
    }

    /** The branded "reset your password" message. */
    public function passwordReset(string $to, string $name, string $link, int $ttlMinutes): bool
    {
        $app  = htmlspecialchars((string) ($this->config['app']['name'] ?? 'NORIS CCTV'), ENT_QUOTES);
        $who  = htmlspecialchars($name, ENT_QUOTES);
        $url  = htmlspecialchars($link, ENT_QUOTES);

        $html = <<<HTML
<!doctype html>
<html><body style="margin:0;padding:24px;background:#f4f6f9;font-family:Segoe UI,Arial,sans-serif;color:#16263d">
  <div style="max-width:520px;margin:0 auto;background:#fff;border-radius:12px;padding:32px">
    <h2 style="margin:0 0 6px;font-size:20px">{$app}</h2>
    <p style="margin:0 0 22px;color:#6b7a90;font-size:13px">Password reset request</p>
    <p style="font-size:15px">Hi {$who},</p>
    <p style="font-size:15px;line-height:1.6">
      We received a request to reset your password. Click the button below to choose a new one.
      This link expires in {$ttlMinutes} minutes and can only be used once.
    </p>
    <p style="text-align:center;margin:28px 0">
      <a href="{$url}" style="display:inline-block;padding:13px 28px;background:#16263d;color:#fff;
         text-decoration:none;border-radius:8px;font-weight:600;font-size:15px">Reset my password</a>
    </p>
    <p style="font-size:13px;color:#6b7a90;line-height:1.6">
      If the button does not work, copy this address into your browser:<br>
      <span style="word-break:break-all;color:#16263d">{$url}</span>
    </p>
    <hr style="border:none;border-top:1px solid #e6eaf0;margin:26px 0">
    <p style="font-size:12px;color:#8a97a8;line-height:1.6;margin:0">
      Didn't ask for this? You can safely ignore this email — your password stays unchanged.
    </p>
  </div>
</body></html>
HTML;

        return $this->send($to, "Reset your {$app} password", $html);
    }
}
