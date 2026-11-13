-- P21 automatic game login: audit trail of one-time launch tickets (LAUNCHER §2.3.2). The ticket itself is never
-- stored: only its SHA-256 here, and a salted SRP6 verifier in the core's auth.account_launch_ticket (which the
-- authserver claims and deletes on first use).
CREATE TABLE launch_ticket (
  id           BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  ticket_hash  BINARY(32)      NOT NULL,
  account_id   INT UNSIGNED    NOT NULL,
  realm_id     INT UNSIGNED    NOT NULL,
  session_id   CHAR(36)        NOT NULL,
  ip_prefix    VARCHAR(64)     NOT NULL,
  created_at   BIGINT          NOT NULL,
  expires_at   BIGINT          NOT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_launch_ticket_hash (ticket_hash),
  KEY idx_launch_ticket_account (account_id, created_at),
  KEY idx_launch_ticket_expires (expires_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
