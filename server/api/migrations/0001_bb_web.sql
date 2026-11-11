-- bb_web: bb-api's own schema (WEBSITE §5.2). Applied only by `bb-api migrate` (sqlx migrations, checksummed);
-- never edit an applied file — add 0002_*.sql instead. Times are Unix seconds (BIGINT). Tokens are stored only as
-- SHA-256 of the secret. IPs only as /24 or /48 prefixes. Passwords never: pending registrations hold the SRP6
-- salt + verifier computed at registration.

CREATE TABLE registration (
  token_hash     BINARY(32)    NOT NULL,
  username       VARCHAR(17)   NOT NULL,
  email          VARCHAR(255)  NOT NULL,
  email_lc       VARCHAR(255)  NOT NULL,
  salt           BINARY(32)    NOT NULL,
  verifier       BINARY(32)    NOT NULL,
  rules_version  VARCHAR(16)   NOT NULL,
  locale         VARCHAR(16)   NOT NULL DEFAULT 'en',
  ip_prefix      VARCHAR(64)   NOT NULL,
  created_at     BIGINT        NOT NULL,
  expires_at     BIGINT        NOT NULL,
  PRIMARY KEY (token_hash),
  UNIQUE KEY uq_registration_username (username),
  KEY idx_registration_email (email_lc),
  KEY idx_registration_expires (expires_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE account_profile (
  account_id              INT UNSIGNED  NOT NULL,
  email                   VARCHAR(255)  NULL,
  email_lc                VARCHAR(255)  NULL,
  email_verified          TINYINT       NOT NULL DEFAULT 0,
  rules_accepted_version  VARCHAR(16)   NULL,
  armory_visibility       ENUM('public','hidden') NOT NULL DEFAULT 'public',
  delete_after            BIGINT        NULL,
  created_at              BIGINT        NOT NULL,
  updated_at              BIGINT        NOT NULL,
  PRIMARY KEY (account_id),
  KEY idx_profile_email (email_lc)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE hidden_character (
  guid        INT UNSIGNED NOT NULL,
  account_id  INT UNSIGNED NOT NULL,
  PRIMARY KEY (guid),
  KEY idx_hidden_account (account_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Web sessions (cookie) and launcher sessions (bearer). expires_at = absolute end; idle_secs > 0 adds a sliding
-- idle timeout on last_seen_at.
CREATE TABLE session (
  id            CHAR(36)      NOT NULL,
  token_hash    BINARY(32)    NOT NULL,
  account_id    INT UNSIGNED  NOT NULL,
  kind          ENUM('web','launcher') NOT NULL,
  device_id     VARCHAR(64)   NULL,
  device_name   VARCHAR(64)   NOT NULL,
  ip_prefix     VARCHAR(64)   NOT NULL,
  created_at    BIGINT        NOT NULL,
  last_seen_at  BIGINT        NOT NULL,
  expires_at    BIGINT        NOT NULL,
  idle_secs     INT UNSIGNED  NOT NULL DEFAULT 0,
  revoked_at    BIGINT        NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_session_token (token_hash),
  KEY idx_session_account (account_id, revoked_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Feed tokens (LAUNCHER §2.3, §5 forward_auth): scoped to channels, one per launcher session/device.
CREATE TABLE feed_token (
  id            CHAR(36)      NOT NULL,
  token_hash    BINARY(32)    NOT NULL,
  account_id    INT UNSIGNED  NOT NULL,
  session_id    CHAR(36)      NULL,
  device_id     VARCHAR(64)   NULL,
  channels      VARCHAR(128)  NOT NULL,
  created_at    BIGINT        NOT NULL,
  last_seen_at  BIGINT        NOT NULL,
  expires_at    BIGINT        NOT NULL,
  revoked_at    BIGINT        NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_feed_token (token_hash),
  KEY idx_feed_account (account_id, revoked_at),
  KEY idx_feed_session (session_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Single-use email tokens: password reset and email change.
CREATE TABLE email_token (
  token_hash  BINARY(32)    NOT NULL,
  kind        ENUM('reset','email_change') NOT NULL,
  account_id  INT UNSIGNED  NOT NULL,
  new_email   VARCHAR(255)  NULL,
  created_at  BIGINT        NOT NULL,
  expires_at  BIGINT        NOT NULL,
  used_at     BIGINT        NULL,
  PRIMARY KEY (token_hash),
  KEY idx_email_token_account (account_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ALTCHA replay store (signature of every accepted solution until it expires).
CREATE TABLE captcha_used (
  signature   CHAR(64)  NOT NULL,
  expires_at  BIGINT    NOT NULL,
  PRIMARY KEY (signature),
  KEY idx_captcha_expires (expires_at)
) ENGINE=InnoDB DEFAULT CHARSET=ascii COLLATE=ascii_bin;

-- Realm status samples for /v1/realm/status/history (kept realm.history_keep_days).
CREATE TABLE status_sample (
  t               BIGINT        NOT NULL,
  online          TINYINT       NOT NULL,
  auth_online     TINYINT       NOT NULL,
  players_online  INT UNSIGNED  NOT NULL,
  PRIMARY KEY (t)
) ENGINE=InnoDB;

-- Security-relevant events (login, password/email change, sessions revoked, character services, deletes).
CREATE TABLE audit_log (
  id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  at          BIGINT          NOT NULL,
  account_id  INT UNSIGNED    NULL,
  event       VARCHAR(48)     NOT NULL,
  ip_prefix   VARCHAR(64)     NOT NULL,
  detail      VARCHAR(255)    NULL,
  PRIMARY KEY (id),
  KEY idx_audit_account (account_id, at),
  KEY idx_audit_at (at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
