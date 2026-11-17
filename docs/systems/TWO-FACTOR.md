# TWO-FACTOR — optional authenticator-app codes for the Atherion account

Status: **code complete and tested (bb-api integration tests, website and launcher mock tests); not deployed.**
Branch `feat/two-factor` (not merged, not published). Owner of the API side: `server/api` (README "Two-factor
authentication").

## 1. What it is

An account can turn on a second sign-in step with any authenticator app (TOTP, RFC 6238: HMAC-SHA-1, 6 digits, 30 s
steps, codes accepted from one step before to one step after the server clock). Off by default; each player chooses.

| | |
|---|---|
| Turn on | Website → Account → Security → Two-factor authentication → Enable: the page shows the secret (text + `otpauth://` link, issuer "Atherion"). Scan or type it into the app, then enter a code to confirm. Only then is it active. |
| Recovery codes | 10 one-time codes are shown **once**, right after confirming. Each works once instead of an app code. They are stored only as keyed hashes; nobody (staff included) can show them again. |
| Turn off | Same section → Disable: needs the password **and** a current app code or a recovery code. |
| Status | `GET /v1/account/2fa` (on/off, since when, recovery codes left); also in the data export (`twoFactor`). |

## 2. What is protected

* **Website sign-in** (`POST /v1/auth/web/login`) and **launcher sign-in** (`POST /v1/auth/login`): with 2FA on, a
  correct password without a valid code gets `401 otp_required` and no session. The website and the launcher then ask
  for the 6-digit code (or a recovery code) and send the login again with `otp` / `recoveryCode`.
* A wrong or reused code counts as a failed login: the same per-account lockout (exponential, after 10 failures) and the
  website captcha (from the 3rd failure) apply. A code is never accepted twice (the last used time step is stored), and
  an older code than the last used one is refused too.
* Everything a session can do afterwards (account page, shop, bug reports, the launcher's automatic game login ticket)
  is behind the protected sign-in. Sessions that existed before 2FA was turned on stay valid; sign out other sessions
  from the account page (Sessions) after turning it on if needed.
* Audit log events: `2fa_enabled`, `2fa_disabled`, `2fa_disable_failed`, `login_otp_failed`, `recovery_code_used`.
  Notice mails go to the verified address when 2FA is turned on or off.

## 3. What is NOT protected

* **The game login with the password.** The 3.3.5a client (build 12340) cannot send a token, so a player who types the
  account name and password into the game's own login screen gets in without a code. The core's `account.totp_secret`
  column and the authserver are not touched by this feature. A player who wants the second factor to cover the game too
  should start the game only from the launcher (automatic login ticket after a 2FA sign-in) and use a strong password
  that is not used anywhere else.
* Password reset by email: it changes the password but does **not** turn 2FA off, so a stolen mailbox alone does not
  open the website or launcher (the game login, see above, is still password-only).

## 4. Recovery

1. Lost the phone but have the recovery codes: sign in with a recovery code (the login form's "use a recovery code"
   link), then Disable and Enable again with the new phone; this gives 10 new codes.
2. Few codes left: Disable and Enable again (the status shows `recoveryCodesLeft`).
3. No phone and no recovery codes: staff can remove 2FA after verifying ownership by other means (the account's
   verified email, characters, purchase history). Ops step (WSL, schema `bb_web`), then tell the player to set it up
   again:
   ```sql
   DELETE FROM bb_web.account_recovery_code WHERE account_id = <id>;
   DELETE FROM bb_web.account_totp WHERE account_id = <id>;
   ```
4. Server key: the secrets are sealed with a key derived from `BB_API_MASTER_KEY` (`server/api/api.env`). That key is part
   of every backup of `api.env`; if it is lost or changed, 2FA accounts cannot sign in to the website/launcher (the API
   answers 503) until it is restored or step 3 is done for them.

## 5. Implementation

| Part | Where |
|---|---|
| TOTP, base32, sealing, recovery codes | `server/api/crates/bb-api/src/totp.rs` (hmac + sha1 + chacha20poly1305; RFC 6238 / RFC 4226 vectors in the unit tests) |
| Endpoints + login check | `src/routes/two_factor.rs`, `src/routes/login.rs` (`check_credentials`) |
| Schema | `server/api/migrations/0007_two_factor.sql` (`account_totp`, `account_recovery_code`) |
| Tests | `crates/bb-api/tests/two_factor.rs` (setup/confirm, login with and without a code on both logins, replay, recovery code single use, lockout + captcha, disable) |
| Website | `website/src/islands/TwoFactor.svelte` (security page; QR from the dependency-free `qr.ts`), `LoginForm.svelte` (code step), strings in `src/i18n/en.security.json`; mock API `dev/mock-api/server.mjs` with fixture `BBTOTP` (secret `JBSWY3DPEHPK3PXP`, recovery codes `TOTPA-AAAA2` … in `fixtures.mjs`); tests `tests/e2e/two-factor.spec.ts`, axe states, `tests/unit/qr.test.ts` |
| Launcher | `ui-v3/src/lib/components/Welcome.svelte` (code step, "Use a recovery code"), `crates/bb-api-client` (`login_2fa`, `SecondFactor`), `src-tauri/src/account.rs` (`auth_login` `otp` / `recovery_code`), `engine-ts`; mock account `TOTP` (code `123456`, recovery code `ABCDE-FGH23`, once per page load); `welcome.tfa.*` keys in all five languages |

`UNVERIFIED:` the website and launcher were tested against their mocks only, not end to end against a running bb-api.
