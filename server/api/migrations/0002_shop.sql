-- bb_web additions for the P20 shop (docs/systems/P20-shop-spec.md). Money (wallet, ledger, orders, payments) lives in
-- the auth DB, created by the core migrations; these are bb-api's own helpers only. Times are Unix seconds.

-- Mock payment provider sessions (spec §9.3). token_hash = SHA-256 of the single-use URL token of the TEST checkout page.
CREATE TABLE shop_mock_session (
  token_hash           BINARY(32)    NOT NULL,
  payment_id           CHAR(26)      NOT NULL,
  provider_payment_id  VARCHAR(64)   NOT NULL,
  account_id           INT UNSIGNED  NOT NULL,
  label                VARCHAR(96)   NOT NULL,
  amount_minor         INT           NOT NULL,
  currency             CHAR(3)       NOT NULL,
  dp                   INT           NOT NULL,
  bonus_dp             INT           NOT NULL DEFAULT 0,
  state                ENUM('open','pending','succeeded','failed','cancelled','refunded','charged_back') NOT NULL,
  refunded_minor       INT           NOT NULL DEFAULT 0,
  created_at           BIGINT        NOT NULL,
  expires_at           BIGINT        NOT NULL,
  used_at              BIGINT        NULL,
  PRIMARY KEY (token_hash),
  UNIQUE KEY uq_mock_ppid (provider_payment_id),
  KEY idx_mock_expires (expires_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Checkout idempotency (spec §14: idempotency key on every POST; shop_payment itself has no key column).
CREATE TABLE shop_checkout_key (
  account_id  INT UNSIGNED  NOT NULL,
  idem_key    VARCHAR(64)   NOT NULL,
  payment_id  CHAR(26)      NOT NULL,
  created_at  BIGINT        NOT NULL,
  PRIMARY KEY (account_id, idem_key),
  KEY idx_checkout_key_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Self-set monthly spending limit (spec §13.5 #20).
CREATE TABLE shop_pref (
  account_id        INT UNSIGNED  NOT NULL,
  monthly_limit_dp  INT           NULL,
  updated_at        BIGINT        NOT NULL,
  PRIMARY KEY (account_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
