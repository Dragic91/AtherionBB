-- P20 shop tables for bb-api's disposable test schema (85-api.sh test-db), written from the contract
-- docs/systems/P20-shop-spec.md §7 (auth + world + characters parts). The REAL tables are created by the core's
-- migrations (data/sql/updates/pending_db_auth|world|characters/rev_*_bb_p20_*.sql, plan row P20.3); this file only
-- mirrors their shape so bb-api can be tested before/without the core. Where bb-api needed a column the §7 sketch
-- does not list, the spec carries a "CHANGED (api):" note (wallet `locked`, signed `dp`, DATETIME times in UTC).
-- All schemas are one in the test DB, so table names must not clash with the core copies in test-core-schema.sql.

-- ------------------------------------------------------------------ world
CREATE TABLE IF NOT EXISTS `shop_category` (
  `id`        INT UNSIGNED NOT NULL,
  `parent_id` INT UNSIGNED NULL,
  `slug`      VARCHAR(48)  NOT NULL,
  `name`      VARCHAR(64)  NOT NULL,
  `icon_path` VARCHAR(128) NULL,
  `sort`      INT          NOT NULL DEFAULT 0,
  `visible`   TINYINT      NOT NULL DEFAULT 1,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_shop_category_slug` (`slug`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `shop_offer` (
  `sku`             VARCHAR(48)  NOT NULL,
  `kind`            ENUM('vanity','item','service','bundle','points') NOT NULL,
  `category_id`     INT UNSIGNED NOT NULL,
  `name`            VARCHAR(96)  NULL,
  `item_id`         INT UNSIGNED NULL,
  `item_count`      INT          NOT NULL DEFAULT 1,
  `service`         ENUM('rename','customize','race','faction','guild_rename') NULL,
  `power_class`     ENUM('cosmetic','convenience','service','currency','progression','power') NOT NULL DEFAULT 'power',
  `origin`          ENUM('ascension-custom','blizzard-model','bronzebeard') NOT NULL DEFAULT 'ascension-custom',
  `price_dp`        INT NULL,
  `price_vp`        INT NULL,
  `price_bt`        INT NULL,
  `flags`           SET('gift_ok','refund_ok','account_unlock','deliver_to_bags','new','featured','limited','hidden') NOT NULL DEFAULT '',
  `available_from`  DATETIME NULL,
  `available_to`    DATETIME NULL,
  `max_per_account` INT NULL,
  `evidence`        VARCHAR(255) NOT NULL,
  `sort`            INT NOT NULL DEFAULT 0,
  `updated_at`      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`sku`),
  KEY `idx_shop_offer_cat` (`category_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `shop_bundle_line` (
  `bundle_sku` VARCHAR(48) NOT NULL,
  `line_sku`   VARCHAR(48) NOT NULL,
  PRIMARY KEY (`bundle_sku`, `line_sku`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `shop_price_rule` (
  `id`        INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `scope`     ENUM('offer','category','all') NOT NULL,
  `ref`       VARCHAR(48) NULL,
  `pct`       INT NULL,
  `price_dp`  INT NULL,
  `starts_at` DATETIME NOT NULL,
  `ends_at`   DATETIME NOT NULL,
  `label`     VARCHAR(64) NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `shop_pack` (
  `id`          INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `sku`         VARCHAR(48) NOT NULL,
  `dp`          INT NOT NULL,
  `bonus_dp`    INT NOT NULL DEFAULT 0,
  `price_minor` INT NOT NULL,
  `currency`    CHAR(3) NOT NULL DEFAULT 'USD',
  `evidence`    VARCHAR(255) NOT NULL,
  `enabled`     TINYINT NOT NULL DEFAULT 1,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_shop_pack_sku` (`sku`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `shop_promo` (
  `id`              INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `kind`            ENUM('multiplier','threshold_gift','bonus') NOT NULL,
  `value`           INT NOT NULL DEFAULT 0,
  `gift_sku`        VARCHAR(48) NULL,
  `threshold_minor` INT NULL,
  `starts_at`       DATETIME NULL,
  `ends_at`         DATETIME NULL,
  `enabled`         TINYINT NOT NULL DEFAULT 0,
  `label`           VARCHAR(96) NULL,
  `evidence`        VARCHAR(255) NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ------------------------------------------------------------------ auth
CREATE TABLE IF NOT EXISTS `shop_wallet` (
  `account_id` INT UNSIGNED NOT NULL,
  `dp`         INT NOT NULL DEFAULT 0,
  `vp`         INT UNSIGNED NOT NULL DEFAULT 0,
  `promo_dp`   INT UNSIGNED NOT NULL DEFAULT 0,
  `locked`     TINYINT NOT NULL DEFAULT 0,
  `version`    BIGINT UNSIGNED NOT NULL DEFAULT 0,
  `updated_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`account_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `shop_ledger` (
  `id`            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `account_id`    INT UNSIGNED NOT NULL,
  `currency`      ENUM('DP','VP') NOT NULL,
  `delta`         INT NOT NULL,
  `balance_after` INT NOT NULL,
  `reason`        ENUM('payment','pack_bonus','promo','vote','gm_grant','purchase','refund','chargeback','gift_sent','gift_received','correction') NOT NULL,
  `order_id`      CHAR(26) NULL,
  `payment_id`    CHAR(26) NULL,
  `actor`         VARCHAR(64) NOT NULL,
  `note`          VARCHAR(255) NULL,
  `created_at`    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_shop_ledger_account` (`account_id`, `id`),
  KEY `idx_shop_ledger_payment` (`payment_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `shop_order` (
  `id`              CHAR(26) NOT NULL,
  `account_id`      INT UNSIGNED NOT NULL,
  `idem_key`        VARCHAR(64) NOT NULL,
  `surface`         ENUM('ingame','web','launcher','gm') NOT NULL,
  `realm_id`        INT UNSIGNED NOT NULL,
  `target_guid`     INT UNSIGNED NULL,
  `gift_to_account` INT UNSIGNED NULL,
  `gift_message`    VARCHAR(140) NULL,
  `state`           ENUM('created','paid','delivering','delivered','partially_delivered','failed','refund_requested','refunded','cancelled') NOT NULL,
  `total_dp`        INT NOT NULL DEFAULT 0,
  `total_vp`        INT NOT NULL DEFAULT 0,
  `created_at`      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `paid_at`         DATETIME NULL,
  `delivered_at`    DATETIME NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_shop_order_idem` (`account_id`, `idem_key`),
  KEY `idx_shop_order_state` (`state`, `realm_id`),
  KEY `idx_shop_order_gift` (`gift_to_account`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `shop_order_line` (
  `order_id`     CHAR(26) NOT NULL,
  `line_no`      SMALLINT UNSIGNED NOT NULL,
  `sku`          VARCHAR(48) NOT NULL,
  `kind`         ENUM('vanity','item','service','bundle','points') NOT NULL,
  `item_id`      INT UNSIGNED NULL,
  `count`        INT NOT NULL DEFAULT 1,
  `price_dp`     INT NOT NULL DEFAULT 0,
  `price_vp`     INT NOT NULL DEFAULT 0,
  `state`        ENUM('pending','delivered','skipped_owned','mailed','failed','refunded') NOT NULL,
  `delivered_at` DATETIME NULL,
  `detail`       VARCHAR(255) NULL,
  PRIMARY KEY (`order_id`, `line_no`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `shop_payment` (
  `id`                  CHAR(26) NOT NULL,
  `account_id`          INT UNSIGNED NOT NULL,
  `provider`            VARCHAR(16) NOT NULL,
  `provider_payment_id` VARCHAR(128) NOT NULL,
  `pack_sku`            VARCHAR(48) NOT NULL,
  `amount_minor`        INT NOT NULL,
  `currency`            CHAR(3) NOT NULL,
  `state`               ENUM('created','pending','succeeded','failed','cancelled','refunded','charged_back') NOT NULL,
  `test`                TINYINT NOT NULL DEFAULT 0,
  `created_at`          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at`          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_shop_payment_provider` (`provider`, `provider_payment_id`),
  KEY `idx_shop_payment_account` (`account_id`, `created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `shop_payment_event` (
  `provider`       VARCHAR(16)  NOT NULL,
  `event_id`       VARCHAR(128) NOT NULL,
  `payment_id`     CHAR(26)     NULL,
  `type`           VARCHAR(32)  NOT NULL,
  `received_at`    TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `payload_sha256` CHAR(64)     NOT NULL,
  PRIMARY KEY (`provider`, `event_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `shop_wishlist` (
  `account_id`  INT UNSIGNED NOT NULL,
  `sku`         VARCHAR(48) NOT NULL,
  `added_at`    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `notify_sale` TINYINT NOT NULL DEFAULT 1,
  PRIMARY KEY (`account_id`, `sku`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `shop_notice` (
  `id`         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `account_id` INT UNSIGNED NOT NULL,
  `kind`       ENUM('delivered','gift','refund','sale','balance','preview') NOT NULL,
  `order_id`   CHAR(26) NULL,
  `sku`        VARCHAR(48) NULL,
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `seen_at`    DATETIME NULL,
  PRIMARY KEY (`id`),
  KEY `idx_shop_notice_account` (`account_id`, `seen_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `shop_audit` (
  `id`            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `at`            TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `actor_account` INT UNSIGNED NULL,
  `actor_kind`    ENUM('player','gm','api','worker','provider') NOT NULL,
  `action`        VARCHAR(48) NOT NULL,
  `order_id`      CHAR(26) NULL,
  `detail`        JSON NULL,
  PRIMARY KEY (`id`),
  KEY `idx_shop_audit_order` (`order_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ------------------------------------------------------------------ characters (existing CoA table, structure only)
CREATE TABLE IF NOT EXISTS `account_vanity_collection` (
  `account_id` INT UNSIGNED NOT NULL,
  `item_id`    INT UNSIGNED NOT NULL,
  PRIMARY KEY (`account_id`, `item_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
