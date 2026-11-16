-- Character service "unstuck" (POST /v1/account/characters/{guid}/unstuck): last use per character, for the
-- per-character cooldown (accounts.unstuck_cooldown_secs). The move itself goes to the core's characters table.
CREATE TABLE character_unstuck (
  guid        INT UNSIGNED    NOT NULL,
  account_id  INT UNSIGNED    NOT NULL,
  used_at     BIGINT          NOT NULL,
  PRIMARY KEY (guid),
  KEY idx_character_unstuck_account (account_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
