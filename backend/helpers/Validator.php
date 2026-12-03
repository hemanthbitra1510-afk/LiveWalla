<?php
declare(strict_types=1);

namespace App\Helpers;

/**
 * Tiny rule-based validator.
 * Usage:
 *   $v = Validator::make($data, [
 *      'name'  => 'required|string|max:120',
 *      'email' => 'required|email',
 *      'channels' => 'required|in:1,4,8,16,32,64',
 *   ]);
 *   if ($v->fails()) Response::error('Validation failed', 422, ['errors' => $v->errors()]);
 */
final class Validator
{
    private array $errors = [];

    private function __construct(private array $data, private array $rules)
    {
        $this->run();
    }

    public static function make(array $data, array $rules): self
    {
        return new self($data, $rules);
    }

    private function run(): void
    {
        foreach ($this->rules as $field => $ruleset) {
            $value = $this->data[$field] ?? null;
            foreach (explode('|', $ruleset) as $rule) {
                [$name, $arg] = array_pad(explode(':', $rule, 2), 2, null);
                $this->apply($field, $value, $name, $arg);
            }
        }
    }

    private function apply(string $field, mixed $value, string $rule, ?string $arg): void
    {
        $isEmpty = $value === null || $value === '';
        switch ($rule) {
            case 'required':
                if ($isEmpty) {
                    $this->errors[$field][] = "$field is required";
                }
                break;
            case 'string':
                if (!$isEmpty && !is_string($value)) {
                    $this->errors[$field][] = "$field must be text";
                }
                break;
            case 'int':
                if (!$isEmpty && filter_var($value, FILTER_VALIDATE_INT) === false) {
                    $this->errors[$field][] = "$field must be an integer";
                }
                break;
            case 'email':
                if (!$isEmpty && !filter_var($value, FILTER_VALIDATE_EMAIL)) {
                    $this->errors[$field][] = "$field must be a valid email";
                }
                break;
            case 'max':
                if (!$isEmpty && mb_strlen((string) $value) > (int) $arg) {
                    $this->errors[$field][] = "$field must be at most $arg characters";
                }
                break;
            case 'min':
                if (!$isEmpty && mb_strlen((string) $value) < (int) $arg) {
                    $this->errors[$field][] = "$field must be at least $arg characters";
                }
                break;
            case 'in':
                $allowed = explode(',', (string) $arg);
                if (!$isEmpty && !in_array((string) $value, $allowed, true)) {
                    $this->errors[$field][] = "$field is invalid";
                }
                break;
        }
    }

    public function fails(): bool
    {
        return $this->errors !== [];
    }

    public function errors(): array
    {
        return $this->errors;
    }
}
