-- In-launcher / website bug reports (POST /v1/bugs, GET /v1/bugs/mine, staff GET|PATCH /v1/bugs/admin*).
-- One row per report. `diagnostics` is the launcher's 10-line diagnostics summary as a JSON object (<= 32 KiB, never
-- logs or files); `staff_note` is the short public answer shown to the reporter next to the status.
CREATE TABLE bug_report (
  id                BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  account_id        INT UNSIGNED    NOT NULL,
  account_name      VARCHAR(32)     NOT NULL,
  category          VARCHAR(16)     NOT NULL,
  title             VARCHAR(120)    NOT NULL,
  body              TEXT            NOT NULL,
  character_guid    INT UNSIGNED    NULL,
  character_name    VARCHAR(24)     NULL,
  zone              VARCHAR(64)     NULL,
  client_version    VARCHAR(32)     NULL,
  launcher_version  VARCHAR(32)     NULL,
  source            VARCHAR(16)     NOT NULL,
  diagnostics       MEDIUMTEXT      NULL,
  status            VARCHAR(16)     NOT NULL DEFAULT 'open',
  staff_note        VARCHAR(500)    NULL,
  ip_prefix         VARCHAR(64)     NOT NULL,
  created_at        BIGINT          NOT NULL,
  updated_at        BIGINT          NOT NULL,
  PRIMARY KEY (id),
  KEY idx_bug_report_account (account_id, created_at),
  KEY idx_bug_report_status (status, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
