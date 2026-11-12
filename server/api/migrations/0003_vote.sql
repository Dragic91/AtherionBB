-- P20.17 vote points (docs/systems/P20-shop-spec.md §5.3). bb_web, Unix seconds. Every site starts DISABLED: public
-- top-list voting implies public operation, which is the owner's decision (P17.6). A site credits VP only through a
-- verified postback (HMAC with the site's shared secret and/or a source-IP allow-list); sites without a postback are
-- never credited (no honour-system credit). No site is seeded: the owner adds them with POST /v1/shop/admin/vote/sites.
CREATE TABLE shop_vote_site (
  id            VARCHAR(32)   NOT NULL,
  name          VARCHAR(64)   NOT NULL,
  url_template  VARCHAR(512)  NOT NULL,          -- must contain {token}; the signed per-account vote token goes there
  cooldown_h    SMALLINT UNSIGNED NOT NULL DEFAULT 12,
  vp_reward     SMALLINT UNSIGNED NOT NULL DEFAULT 1,
  verify        ENUM('hmac','ip','hmac_ip') NOT NULL DEFAULT 'hmac',
  secret        VARCHAR(128)  NULL,              -- postback shared secret (never returned by the API)
  ip_allow      VARCHAR(512)  NULL,              -- comma-separated source IPs of the site's postback
  enabled       TINYINT       NOT NULL DEFAULT 0,
  sort          SMALLINT      NOT NULL DEFAULT 0,
  created_at    BIGINT        NOT NULL,
  updated_at    BIGINT        NOT NULL,
  PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- One row per started vote (one-time token). credited_at is set exactly once, in the same transaction as the ledger row.
CREATE TABLE shop_vote (
  token_hash    BINARY(32)    NOT NULL,
  account_id    INT UNSIGNED  NOT NULL,
  site_id       VARCHAR(32)   NOT NULL,
  started_at    BIGINT        NOT NULL,
  expires_at    BIGINT        NOT NULL,
  credited_at   BIGINT        NULL,
  vp            SMALLINT UNSIGNED NULL,
  PRIMARY KEY (token_hash),
  KEY idx_vote_account_site (account_id, site_id, credited_at),
  KEY idx_vote_expires (expires_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
