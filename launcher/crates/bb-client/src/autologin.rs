//! Automatic game login (P21, LAUNCHER §2.3.2): hand the one-time launch ticket to the client and remove it
//! again.
//!
//! Channel: `WTF\Config.wtf`, two stock CVars the 3.3.5a client loads at start:
//!   `SET accountName "<ACCOUNT>"` and `SET accountList "BBLT1:<TICKET>[:E]"`.
//! `accountList` normally holds the remembered Battle.net game-account list, which a 3.3.5a realm without
//! Battle.net never fills. Our glue file (`client/glue/Bronzebeard_AutoLogin.lua`, patch-ZYBB) reads it once,
//! clears it with `SetCVar` (so the client never saves it back), hides the login frame and calls
//! `DefaultServerLogin`. The launcher removes the line from the file as soon as the client has loaded its glue
//! (`Logs\GlueXML.log` written after the spawn), at the latest after [`SCRUB_DEADLINE`], when the game exits,
//! when the spawn fails, and before every launch (left-overs of a crash). The ticket is single use and valid
//! for 60 s; it never appears in a log, a step detail or a backup.

use std::path::Path;
use std::time::{Duration, Instant, SystemTime};

use crate::error::{ClientError, Result};

pub const CVAR: &str = "accountList";
pub const PREFIX: &str = "BBLT1:";
/// Remove the ticket line at the latest this long after the spawn (the ticket's own validity).
pub const SCRUB_DEADLINE: Duration = Duration::from_secs(60);

/// What Play hands to the client. The ticket is zeroed on drop and never printed.
pub struct TicketLaunch {
    pub account: String,
    ticket: String,
    pub enter_world: bool,
}

impl TicketLaunch {
    pub fn new(account: &str, ticket: &str, enter_world: bool) -> Self {
        TicketLaunch {
            account: account.to_string(),
            ticket: ticket.to_string(),
            enter_world,
        }
    }
}

impl Clone for TicketLaunch {
    fn clone(&self) -> Self {
        TicketLaunch::new(&self.account, &self.ticket, self.enter_world)
    }
}

impl std::fmt::Debug for TicketLaunch {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.debug_struct("TicketLaunch")
            .field("account", &self.account)
            .field("ticket", &"<redacted>")
            .field("enter_world", &self.enter_world)
            .finish()
    }
}

impl Drop for TicketLaunch {
    fn drop(&mut self) {
        wipe(&mut self.ticket);
    }
}

fn wipe(s: &mut String) {
    // SAFETY: zero bytes are valid UTF-8, the length is unchanged.
    unsafe { s.as_bytes_mut().fill(0) };
    s.clear();
}

/// 26 upper-case base32 characters (what bb-api issues; unchanged by the client's upper-casing).
pub fn valid_ticket(t: &str) -> bool {
    t.len() == 26
        && t.bytes()
            .all(|b| b.is_ascii_uppercase() || (b'2'..=b'7').contains(&b))
}

/// Account names the authserver can hold (upper-cased Latin letters, digits; ≤ 17).
pub fn valid_account(a: &str) -> bool {
    !a.is_empty() && a.len() <= 17 && a.bytes().all(|b| b.is_ascii_alphanumeric())
}

fn is_ticket_line(line: &str) -> bool {
    let t = line.trim_start();
    if t.len() < 4 || !t[..4].eq_ignore_ascii_case("set ") {
        return false;
    }
    let rest = t[4..].trim_start();
    let Some((name, value)) = rest.split_once(char::is_whitespace) else {
        return false;
    };
    name.eq_ignore_ascii_case(CVAR) && value.trim().trim_matches('"').starts_with(PREFIX)
}

/// Write `accountName` + the ticket into `WTF\Config.wtf`. No backup is made (the one-time
/// `config-backups\Config.wtf.orig` of [`crate::wtf::edit_config`] must never hold a ticket) and nothing
/// about the value is returned.
pub fn write(root: &Path, t: &TicketLaunch) -> Result<()> {
    if !valid_ticket(&t.ticket) || !valid_account(&t.account) {
        return Err(ClientError::new(
            "invalid_ticket",
            "refusing an invalid login ticket",
        ));
    }
    let p = crate::wtf::config_path(root);
    let old = std::fs::read(&p).ok();
    let mut old = String::from_utf8_lossy(old.as_deref().unwrap_or(b"")).into_owned();
    let mut value = format!(
        "{PREFIX}{}{}",
        t.ticket,
        if t.enter_world { ":E" } else { "" }
    );
    let (mut new, _) = crate::wtf::edit_text(
        &old,
        None,
        &[("accountName", t.account.as_str()), (CVAR, value.as_str())],
    );
    let r = crate::replace_file(&p, new.as_bytes());
    wipe(&mut value);
    wipe(&mut new);
    wipe(&mut old);
    r
}

/// Remove our ticket line from `WTF\Config.wtf` (other `accountList` values stay). `Ok(true)` if one was
/// removed.
pub fn scrub(root: &Path) -> Result<bool> {
    let p = crate::wtf::config_path(root);
    let Ok(bytes) = std::fs::read(&p) else {
        return Ok(false);
    };
    let mut old = String::from_utf8_lossy(&bytes).into_owned();
    if !old.split('\n').any(is_ticket_line) {
        wipe(&mut old);
        return Ok(false);
    }
    let crlf = old.contains("\r\n");
    let nl = if crlf { "\r\n" } else { "\n" };
    let mut kept: Vec<&str> = vec![];
    for line in old.split('\n') {
        let l = line.strip_suffix('\r').unwrap_or(line);
        if !l.is_empty() && !is_ticket_line(l) {
            kept.push(l);
        }
    }
    let mut new = kept.join(nl);
    if !new.is_empty() {
        new.push_str(nl);
    }
    let r = crate::replace_file(&p, new.as_bytes());
    wipe(&mut new);
    wipe(&mut old);
    r.map(|_| true)
}

/// Why the ticket line was removed (logged; never contains the value).
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ScrubReason {
    GlueLoaded,
    GameExited,
    Deadline,
}

/// Block until the client has loaded its glue (`Logs\GlueXML.log` modified at or after `spawned`, plus a short
/// grace), the process ended (`alive` false) or [`SCRUB_DEADLINE`] / `deadline` passed; then [`scrub`].
pub fn wait_and_scrub(
    root: &Path,
    spawned: SystemTime,
    deadline: Duration,
    alive: impl Fn() -> bool,
) -> (ScrubReason, Result<bool>) {
    let start = Instant::now();
    let glue_log = root.join("Logs").join("GlueXML.log");
    let reason = loop {
        if !alive() {
            break ScrubReason::GameExited;
        }
        let loaded = std::fs::metadata(&glue_log)
            .and_then(|m| m.modified())
            .is_ok_and(|m| m >= spawned);
        if loaded {
            std::thread::sleep(Duration::from_secs(2));
            break ScrubReason::GlueLoaded;
        }
        if start.elapsed() >= deadline.min(SCRUB_DEADLINE) {
            break ScrubReason::Deadline;
        }
        std::thread::sleep(Duration::from_millis(250));
    };
    (reason, scrub(root))
}

#[cfg(test)]
mod tests {
    use super::*;

    const T: &str = "ABCDEFGHIJKLMNOPQRSTUVWX23";

    fn cfg(root: &Path) -> String {
        std::fs::read_to_string(crate::wtf::config_path(root)).unwrap_or_default()
    }

    #[test]
    fn ticket_and_account_rules() {
        assert!(valid_ticket(T));
        assert!(!valid_ticket(&T.to_ascii_lowercase()));
        assert!(!valid_ticket("ABC"));
        assert!(
            !valid_ticket("ABCDEFGHIJKLMNOPQRSTUVWX01"),
            "0 and 1 are not base32"
        );
        assert!(valid_account("DRAGICGM"));
        assert!(
            !valid_account("A\"B") && !valid_account("") && !valid_account("ABCDEFGHIJKLMNOPQR")
        );
    }

    #[test]
    fn write_then_scrub_keeps_everything_else() {
        let d = tempfile::tempdir().unwrap();
        let wtf = d.path().join("WTF");
        std::fs::create_dir_all(&wtf).unwrap();
        std::fs::write(
            wtf.join("Config.wtf"),
            "SET realmList \"127.0.0.1\"\r\nSET gxWindow \"1\"\r\n",
        )
        .unwrap();
        write(d.path(), &TicketLaunch::new("DRAGICGM", T, false)).unwrap();
        let c = cfg(d.path());
        assert!(c.contains("SET accountName \"DRAGICGM\"\r\n"), "{c}");
        assert!(c.contains(&format!("SET accountList \"BBLT1:{T}\"\r\n")));
        assert!(
            c.contains("SET gxWindow \"1\"\r\n"),
            "CRLF and other lines kept"
        );
        assert!(
            !d.path().join(".bronzebeard").exists(),
            "no backup holds a ticket"
        );
        assert!(scrub(d.path()).unwrap());
        let c = cfg(d.path());
        assert!(!c.contains("BBLT1") && !c.contains(T), "{c}");
        assert_eq!(
            c,
            "SET realmList \"127.0.0.1\"\r\nSET gxWindow \"1\"\r\nSET accountName \"DRAGICGM\"\r\n"
        );
        assert!(!scrub(d.path()).unwrap(), "nothing left to scrub");
        let left: Vec<_> = std::fs::read_dir(&wtf)
            .unwrap()
            .map(|e| e.unwrap().file_name())
            .collect();
        assert_eq!(left.len(), 1, "no temp file left: {left:?}");
    }

    #[test]
    fn enter_world_flag_and_replacing_an_old_ticket() {
        let d = tempfile::tempdir().unwrap();
        write(
            d.path(),
            &TicketLaunch::new("BBPLAYER", "BBBBBBBBBBBBBBBBBBBBBBBBBB", false),
        )
        .unwrap();
        write(d.path(), &TicketLaunch::new("BBPLAYER", T, true)).unwrap();
        let c = cfg(d.path());
        assert_eq!(c.matches("accountList").count(), 1, "{c}");
        assert!(c.contains(&format!("SET accountList \"BBLT1:{T}:E\"")));
        assert!(!c.contains("BBBBBBBB"));
    }

    #[test]
    fn scrub_leaves_a_foreign_account_list_alone() {
        let d = tempfile::tempdir().unwrap();
        let wtf = d.path().join("WTF");
        std::fs::create_dir_all(&wtf).unwrap();
        std::fs::write(wtf.join("Config.wtf"), "SET accountList \"!WOW1|WOW2|\"\n").unwrap();
        assert!(!scrub(d.path()).unwrap());
        assert_eq!(cfg(d.path()), "SET accountList \"!WOW1|WOW2|\"\n");
        // a lower-case "set accountlist" written by the client is still ours if it carries our prefix
        std::fs::write(
            wtf.join("Config.wtf"),
            "set accountlist \"BBLT1:XYZ\"\nSET a \"1\"\n",
        )
        .unwrap();
        assert!(scrub(d.path()).unwrap());
        assert_eq!(cfg(d.path()), "SET a \"1\"\n");
    }

    #[test]
    fn invalid_values_are_refused_and_debug_is_redacted() {
        let d = tempfile::tempdir().unwrap();
        assert!(write(d.path(), &TicketLaunch::new("DRAGICGM", "short", false)).is_err());
        assert!(write(d.path(), &TicketLaunch::new("BAD\"NAME", T, false)).is_err());
        assert!(!crate::wtf::config_path(d.path()).exists());
        let dbg = format!("{:?}", TicketLaunch::new("DRAGICGM", T, true));
        assert!(!dbg.contains(T) && dbg.contains("<redacted>"), "{dbg}");
    }

    #[test]
    fn wait_and_scrub_on_glue_load_exit_and_deadline() {
        let d = tempfile::tempdir().unwrap();
        let t = TicketLaunch::new("DRAGICGM", T, false);
        // process gone → immediate scrub
        write(d.path(), &t).unwrap();
        let (r, ok) = wait_and_scrub(d.path(), SystemTime::now(), SCRUB_DEADLINE, || false);
        assert_eq!(r, ScrubReason::GameExited);
        assert!(ok.unwrap());
        // deadline
        write(d.path(), &t).unwrap();
        let (r, ok) = wait_and_scrub(
            d.path(),
            SystemTime::now(),
            Duration::from_millis(300),
            || true,
        );
        assert_eq!(r, ScrubReason::Deadline);
        assert!(ok.unwrap());
        // glue loaded: GlueXML.log written after the spawn
        write(d.path(), &t).unwrap();
        let spawned = SystemTime::now() - Duration::from_secs(1);
        std::fs::create_dir_all(d.path().join("Logs")).unwrap();
        std::fs::write(d.path().join("Logs").join("GlueXML.log"), "loaded").unwrap();
        let (r, ok) = wait_and_scrub(d.path(), spawned, SCRUB_DEADLINE, || true);
        assert_eq!(r, ScrubReason::GlueLoaded);
        assert!(ok.unwrap());
        assert!(!cfg(d.path()).contains("BBLT1"));
    }
}
