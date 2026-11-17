-- Two-factor authentication for the website and launcher sign-in (docs/systems/TWO-FACTOR.md). The game login and the
-- core's account.totp_secret are not involved. `secret_sealed` = nonce ‖ ChaCha20-Poly1305(server key, secret, aad =
-- account id); `enabled_at` NULL = set up but not confirmed yet; `last_step` = newest accepted TOTP step (a code is
-- never accepted twice).
CREATE TABLE account_totp (
  account_id     INT UNSIGNED    NOT NULL,
  secret_sealed  VARBINARY(64)   NOT NULL,
  enabled_at     BIGINT          NULL,
  last_step      BIGINT          NULL,
  created_at     BIGINT          NOT NULL,
  updated_at     BIGINT          NOT NULL,
  PRIMARY KEY (account_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- One-time recovery codes (10 per enable), stored only as HMAC-SHA-256(server key, account id ‖ code).
CREATE TABLE account_recovery_code (
  account_id  INT UNSIGNED  NOT NULL,
  code_hash   BINARY(32)    NOT NULL,
  used_at     BIGINT        NULL,
  created_at  BIGINT        NOT NULL,
  PRIMARY KEY (account_id, code_hash)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
