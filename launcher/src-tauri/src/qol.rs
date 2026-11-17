//! Quality-of-life state of the launcher (no server part). Kept out of settings.json on purpose: the settings
//! sanitiser drops unknown keys, and none of this is a setting.
//!
//! * **What's new**: `launcher-state.json` (config dir) remembers the last launcher version the player saw and the
//!   release notes of the update that was installed (written by `selfupdate::launcher_update_install` right before
//!   the installer runs). On the first start of a different version the UI shows those notes once; dismissing
//!   stores the version. A fresh install (no last-seen version, no pending notes) shows nothing.
//! * **Unread news**: the same file keeps the ids of the news (`news:<id>`) and patch notes (`pn:<version>`) the
//!   player opened, per account (bounded: [`SEEN_KEEP`] ids per account, [`SEEN_ACCOUNTS`] accounts, oldest
//!   dropped first). Signed out / offline uses the [`LOCAL_ACCOUNT`] key.
//! * **Play sessions**: `play-sessions.json` (local data dir) records every game start / exit the launcher watched
//!   (`engine::play`), with the character that logged out during the session when the account API knows it.
//!   Bounded to [`SESSIONS_KEEP`] sessions. A session whose launcher quit while the game ran keeps `end: null`
//!   ("length unknown" on the Stats page).

use std::collections::{BTreeMap, VecDeque};
use std::path::{Path, PathBuf};
use std::sync::Mutex;
use std::time::Duration;

use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use tauri::{AppHandle, Manager};

use crate::account;

/// Seen news / patch-note ids kept per account.
pub const SEEN_KEEP: usize = 300;
/// Accounts whose seen ids are kept (least recently changed dropped first).
pub const SEEN_ACCOUNTS: usize = 16;
/// Play sessions kept in play-sessions.json.
pub const SESSIONS_KEEP: usize = 500;
/// Sessions the Stats page lists.
pub const RECENT_SESSIONS: usize = 10;
/// Release notes kept for the what's-new dialog (bytes).
pub const NOTES_MAX: usize = 32 * 1024;
/// Seen-ids key while signed out / offline.
pub const LOCAL_ACCOUNT: &str = "";
/// A character's lastLogout may be this much older than the session start (server / PC clock difference).
pub const CLOCK_SLACK_MS: i64 = 60_000;

pub fn now_ms() -> i64 {
    (time::OffsetDateTime::now_utc().unix_timestamp_nanos() / 1_000_000) as i64
}

// ------------------------------------------------------------------ launcher-state.json

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct PendingNotes {
    pub version: String,
    pub notes: String,
}

#[derive(Debug, Clone, Default, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", default)]
pub struct LauncherState {
    pub last_seen_version: Option<String>,
    pub pending_notes: Option<PendingNotes>,
    /// account name → seen ids, oldest first
    pub seen: BTreeMap<String, VecDeque<String>>,
    /// accounts by last change, oldest first (bounds `seen`)
    pub seen_order: VecDeque<String>,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct WhatsNew {
    pub version: String,
    pub previous: Option<String>,
    pub notes: Option<String>,
}

fn cut(s: &str, max: usize) -> String {
    if s.len() <= max {
        return s.to_string();
    }
    let mut end = max;
    while !s.is_char_boundary(end) {
        end -= 1;
    }
    s[..end].to_string()
}

pub fn seen_id_ok(id: &str) -> bool {
    (1..=128).contains(&id.len()) && id.bytes().all(|b| b.is_ascii_graphic())
}

impl LauncherState {
    /// What to show for the running version, and whether the state changed (a fresh install records its version).
    pub fn whats_new(&mut self, current: &str) -> (Option<WhatsNew>, bool) {
        let notes_for_current = self
            .pending_notes
            .as_ref()
            .filter(|p| p.version == current)
            .map(|p| p.notes.clone());
        match self.last_seen_version.as_deref() {
            Some(v) if v == current => (None, false),
            // fresh install (or the first version with this feature): nothing to announce
            None if notes_for_current.is_none() => {
                self.last_seen_version = Some(current.to_string());
                self.pending_notes = None;
                (None, true)
            }
            prev => (
                Some(WhatsNew {
                    version: current.to_string(),
                    previous: prev.map(str::to_string),
                    notes: notes_for_current.filter(|n| !n.trim().is_empty()),
                }),
                false,
            ),
        }
    }

    pub fn dismiss_whats_new(&mut self, current: &str) {
        self.last_seen_version = Some(current.to_string());
        self.pending_notes = None;
    }

    pub fn set_pending_notes(&mut self, version: &str, notes: &str) {
        self.pending_notes = Some(PendingNotes {
            version: version.to_string(),
            notes: cut(notes, NOTES_MAX),
        });
    }

    /// Seen ids of an account, and whether the account has a seen list yet (the UI baselines a new one).
    pub fn seen_ids(&self, account: &str) -> (Vec<String>, bool) {
        match self.seen.get(account) {
            Some(q) => (q.iter().cloned().collect(), true),
            None => (vec![], false),
        }
    }

    /// Adds ids (invalid ones ignored); an empty list still creates the account's list. Returns whether it changed.
    pub fn mark_seen(&mut self, account: &str, ids: &[String]) -> bool {
        let mut changed = !self.seen.contains_key(account);
        let q = self.seen.entry(account.to_string()).or_default();
        for id in ids.iter().filter(|i| seen_id_ok(i)) {
            if !q.contains(id) {
                q.push_back(id.clone());
                changed = true;
            }
        }
        while q.len() > SEEN_KEEP {
            q.pop_front();
        }
        if changed {
            self.seen_order.retain(|a| a != account);
            self.seen_order.push_back(account.to_string());
            while self.seen_order.len() > SEEN_ACCOUNTS {
                if let Some(old) = self.seen_order.pop_front() {
                    self.seen.remove(&old);
                }
            }
        }
        changed
    }
}

// ------------------------------------------------------------------ play-sessions.json

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct PlaySession {
    /// unix ms (wall clock)
    pub start: i64,
    /// unix ms; None = the launcher did not see the game exit (it quit on Play, or the game still runs)
    pub end: Option<i64>,
    pub profile: String,
    pub account: Option<String>,
    pub realm: Option<String>,
    pub character: Option<String>,
    #[serde(default)]
    pub crashed: bool,
}

#[derive(Debug, Clone, Default, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", default)]
pub struct SessionLog {
    pub sessions: VecDeque<PlaySession>,
}

impl SessionLog {
    pub fn begin(&mut self, s: PlaySession) {
        self.sessions.push_back(s);
        while self.sessions.len() > SESSIONS_KEEP {
            self.sessions.pop_front();
        }
    }

    /// Closes the open session that started at `start`; false when there is none.
    pub fn finish(&mut self, start: i64, end: i64, crashed: bool) -> bool {
        match self
            .sessions
            .iter_mut()
            .rev()
            .find(|s| s.start == start && s.end.is_none())
        {
            Some(s) => {
                s.end = Some(end.max(start));
                s.crashed = crashed;
                true
            }
            None => false,
        }
    }

    pub fn attribute(
        &mut self,
        start: i64,
        character: Option<String>,
        realm: Option<String>,
    ) -> bool {
        match self.sessions.iter_mut().rev().find(|s| s.start == start) {
            Some(s) => {
                if character.is_some() {
                    s.character = character;
                }
                if realm.is_some() {
                    s.realm = realm;
                }
                true
            }
            None => false,
        }
    }

    /// `{totalSec, count, unknown, recent: [session + running]}`; `running` = start of the session the launcher
    /// is watching right now (counted as in progress, not as unknown).
    pub fn summary(&self, running: Option<i64>, now: i64) -> Value {
        let mut total_ms: i64 = 0;
        let mut unknown = 0;
        for s in &self.sessions {
            match s.end {
                Some(e) => total_ms += (e - s.start).max(0),
                None if Some(s.start) == running => total_ms += (now - s.start).max(0),
                None => unknown += 1,
            }
        }
        let recent: Vec<Value> = self
            .sessions
            .iter()
            .rev()
            .take(RECENT_SESSIONS)
            .map(|s| {
                let mut v = serde_json::to_value(s).expect("session json");
                v["running"] = json!(s.end.is_none() && Some(s.start) == running);
                v
            })
            .collect();
        json!({
            "totalSec": total_ms / 1000,
            "count": self.sessions.len(),
            "unknown": unknown,
            "recent": recent,
        })
    }
}

/// RFC 3339 → unix ms.
fn parse_ms(s: &str) -> Option<i64> {
    let t = time::OffsetDateTime::parse(s, &time::format_description::well_known::Rfc3339).ok()?;
    Some((t.unix_timestamp_nanos() / 1_000_000) as i64)
}

/// The character played in a session: the newest lastLogout at or after the start (minus [`CLOCK_SLACK_MS`]);
/// else the only character still online.
pub fn character_of_session(chars: &[bb_api_client::Character], start: i64) -> Option<String> {
    let best = chars
        .iter()
        .filter_map(|c| Some((parse_ms(c.last_logout.as_deref()?)?, c)))
        .filter(|(t, _)| *t >= start - CLOCK_SLACK_MS)
        .max_by_key(|(t, _)| *t)
        .map(|(_, c)| c.name.clone());
    best.or_else(|| {
        let mut online = chars.iter().filter(|c| c.online);
        match (online.next(), online.next()) {
            (Some(c), None) => Some(c.name.clone()),
            _ => None,
        }
    })
}

// ------------------------------------------------------------------ managed state + files

pub struct QolState {
    state_file: PathBuf,
    sessions_file: PathBuf,
    state: Mutex<LauncherState>,
    sessions: Mutex<SessionLog>,
}

fn load<T: serde::de::DeserializeOwned + Default>(p: &Path) -> T {
    match std::fs::read(p) {
        Ok(b) => serde_json::from_slice(&b).unwrap_or_else(|e| {
            tracing::warn!(file = %p.display(), "unreadable, starting empty: {e}");
            T::default()
        }),
        Err(_) => T::default(),
    }
}

fn save<T: Serialize>(p: &Path, v: &T) {
    if let Err(e) = bb_update::fsx::atomic_write_json(p, v) {
        tracing::warn!(file = %p.display(), "not written: {e}");
    }
}

impl QolState {
    pub fn new(config_dir: &Path, local_dir: &Path) -> QolState {
        let state_file = config_dir.join("launcher-state.json");
        let sessions_file = local_dir.join("play-sessions.json");
        QolState {
            state: Mutex::new(load(&state_file)),
            sessions: Mutex::new(load(&sessions_file)),
            state_file,
            sessions_file,
        }
    }

    pub fn with_state<R>(&self, f: impl FnOnce(&mut LauncherState) -> (R, bool)) -> R {
        let mut s = self.state.lock().expect("qol state");
        let (r, changed) = f(&mut s);
        if changed {
            save(&self.state_file, &*s);
        }
        r
    }

    pub fn with_sessions<R>(&self, f: impl FnOnce(&mut SessionLog) -> (R, bool)) -> R {
        let mut s = self.sessions.lock().expect("qol sessions");
        let (r, changed) = f(&mut s);
        if changed {
            save(&self.sessions_file, &*s);
        }
        r
    }
}

fn st(app: &AppHandle) -> tauri::State<'_, QolState> {
    app.state::<QolState>()
}

fn account_key(app: &AppHandle) -> String {
    account::active_session(app)
        .map(|s| s.account.name)
        .unwrap_or_else(|| LOCAL_ACCOUNT.to_string())
}

/// Called by `selfupdate::launcher_update_install` right before the installer quits the app.
pub fn remember_update_notes(app: &AppHandle, version: &str, notes: &str) {
    st(app).with_state(|s| {
        s.set_pending_notes(version, notes);
        ((), true)
    });
}

/// The game started (`engine::play`): records an open session, returns its wall-clock start (unix ms).
pub fn session_started(app: &AppHandle, profile: &str) -> i64 {
    let start = now_ms();
    let account = account::active_session(app).map(|s| s.account.name);
    st(app).with_sessions(|l| {
        l.begin(PlaySession {
            start,
            end: None,
            profile: profile.to_string(),
            account,
            realm: None,
            character: None,
            crashed: false,
        });
        ((), true)
    });
    start
}

/// The game exited (watcher thread): closes the session, then attributes it to a character in the background
/// (the worldserver writes logout_time a moment after the client closes).
pub fn session_ended(app: &AppHandle, start: i64, crashed: bool) {
    let end = now_ms();
    st(app).with_sessions(|l| {
        let ok = l.finish(start, end, crashed);
        (ok, ok)
    });
    tracing::info!(minutes = (end - start) / 60_000, "play session recorded");
    if account::active_session(app).is_none() {
        return;
    }
    let app = app.clone();
    tauri::async_runtime::spawn(async move {
        tokio::time::sleep(Duration::from_secs(3)).await;
        let chars = account::authed(&app, |c| async move { c.characters().await }).await;
        let character = match &chars {
            Ok(c) => character_of_session(c, start),
            Err(e) => {
                tracing::debug!(code = %e.code, "play session: character list unavailable");
                None
            }
        };
        let realm = account::realm_status_api(app.clone())
            .await
            .ok()
            .map(|r| r.name)
            .filter(|n| !n.is_empty());
        if character.is_some() || realm.is_some() {
            st(&app).with_sessions(|l| {
                let ok = l.attribute(start, character, realm);
                (ok, ok)
            });
        }
    });
}

// ------------------------------------------------------------------ commands

/// What's new for the running version (once per version), or null.
#[tauri::command]
pub fn whats_new_get(app: AppHandle) -> Option<WhatsNew> {
    let current = app.package_info().version.to_string();
    st(&app).with_state(|s| s.whats_new(&current))
}

#[tauri::command]
pub fn whats_new_dismiss(app: AppHandle) {
    let current = app.package_info().version.to_string();
    st(&app).with_state(|s| {
        let changed =
            s.last_seen_version.as_deref() != Some(current.as_str()) || s.pending_notes.is_some();
        s.dismiss_whats_new(&current);
        ((), changed)
    });
}

/// `{ids, initialized}` of the active account (`initialized: false` = no seen list yet).
#[tauri::command]
pub fn news_seen_get(app: AppHandle) -> Value {
    let key = account_key(&app);
    let (ids, initialized) = st(&app).with_state(|s| (s.seen_ids(&key), false));
    json!({"ids": ids, "initialized": initialized})
}

#[tauri::command]
pub fn news_seen_mark(app: AppHandle, ids: Vec<String>) {
    let key = account_key(&app);
    let ids: Vec<String> = ids.into_iter().take(SEEN_KEEP).collect();
    st(&app).with_state(|s| ((), s.mark_seen(&key, &ids)));
}

/// Play time recorded on this PC: `{totalSec, count, unknown, recent}`.
#[tauri::command]
pub fn play_sessions_get(app: AppHandle) -> Value {
    let running = app
        .state::<crate::engine::Shell>()
        .game
        .lock()
        .expect("game")
        .as_ref()
        .map(|g| g.started_unix_ms);
    st(&app).with_sessions(|l| (l.summary(running, now_ms()), false))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn fresh_install_shows_nothing_and_records_the_version() {
        let mut s = LauncherState::default();
        assert_eq!(s.whats_new("0.4.0"), (None, true));
        assert_eq!(s.last_seen_version.as_deref(), Some("0.4.0"));
        assert_eq!(s.whats_new("0.4.0"), (None, false));
    }

    #[test]
    fn update_shows_its_notes_once() {
        let mut s = LauncherState {
            last_seen_version: Some("0.3.0".into()),
            ..Default::default()
        };
        s.set_pending_notes("0.4.0", "- faster");
        let (w, changed) = s.whats_new("0.4.0");
        assert!(!changed);
        assert_eq!(
            w,
            Some(WhatsNew {
                version: "0.4.0".into(),
                previous: Some("0.3.0".into()),
                notes: Some("- faster".into())
            })
        );
        // still shown until dismissed (e.g. the launcher closed before the player saw it)
        assert!(s.whats_new("0.4.0").0.is_some());
        s.dismiss_whats_new("0.4.0");
        assert_eq!(s.whats_new("0.4.0"), (None, false));
        assert!(s.pending_notes.is_none());
    }

    #[test]
    fn notes_of_another_version_are_not_shown() {
        // installer failed / a different build was installed by hand: the version changed, the notes do not fit
        let mut s = LauncherState {
            last_seen_version: Some("0.3.0".into()),
            ..Default::default()
        };
        s.set_pending_notes("0.4.0", "- faster");
        let w = s.whats_new("0.4.1").0.unwrap();
        assert_eq!(w.notes, None);
        assert_eq!(w.previous.as_deref(), Some("0.3.0"));
        // blank notes count as none
        s.set_pending_notes("0.4.1", "  \n");
        assert_eq!(s.whats_new("0.4.1").0.unwrap().notes, None);
    }

    #[test]
    fn first_update_after_the_feature_shipped_shows_notes() {
        // last-seen unknown but this launcher installed the update itself
        let mut s = LauncherState::default();
        s.set_pending_notes("0.4.0", "x");
        let w = s.whats_new("0.4.0").0.unwrap();
        assert_eq!((w.previous, w.notes.as_deref()), (None, Some("x")));
    }

    #[test]
    fn notes_are_capped_on_a_char_boundary() {
        let mut s = LauncherState::default();
        let long = "ä".repeat(NOTES_MAX);
        s.set_pending_notes("1", &long);
        let n = &s.pending_notes.unwrap().notes;
        assert!(n.len() <= NOTES_MAX && n.len() >= NOTES_MAX - 1);
    }

    #[test]
    fn seen_ids_are_per_account_and_bounded() {
        let mut s = LauncherState::default();
        assert_eq!(s.seen_ids("alice"), (vec![], false));
        assert!(
            s.mark_seen("alice", &[]),
            "an empty mark creates the list (baseline)"
        );
        assert_eq!(s.seen_ids("alice"), (vec![], true));
        assert!(!s.mark_seen("alice", &[]));
        assert!(s.mark_seen(
            "alice",
            &[
                "news:1".into(),
                "pn:1.2.0".into(),
                "bad id".into(),
                "".into()
            ]
        ));
        assert!(!s.mark_seen("alice", &["news:1".into()]), "already seen");
        assert_eq!(s.seen_ids("alice").0, vec!["news:1", "pn:1.2.0"]);
        assert_eq!(s.seen_ids("bob"), (vec![], false));
        let many: Vec<String> = (0..SEEN_KEEP + 20).map(|i| format!("news:{i}")).collect();
        s.mark_seen("bob", &many);
        let (bob, _) = s.seen_ids("bob");
        assert_eq!(bob.len(), SEEN_KEEP);
        assert_eq!(bob[0], "news:20", "oldest dropped first");
        for i in 0..SEEN_ACCOUNTS {
            s.mark_seen(&format!("acc{i}"), &["news:x".into()]);
        }
        assert_eq!(s.seen.len(), SEEN_ACCOUNTS);
        assert!(!s.seen.contains_key("alice") && !s.seen.contains_key("bob"));
    }

    #[test]
    fn state_round_trips_and_tolerates_unknown_or_missing_keys() {
        let mut s = LauncherState {
            last_seen_version: Some("1".into()),
            ..Default::default()
        };
        s.mark_seen("", &["news:a".into()]);
        let back: LauncherState =
            serde_json::from_value(serde_json::to_value(&s).unwrap()).unwrap();
        assert_eq!(back, s);
        let v: LauncherState =
            serde_json::from_str(r#"{"lastSeenVersion":"2","future":1}"#).unwrap();
        assert_eq!(v.last_seen_version.as_deref(), Some("2"));
    }

    fn sess(start: i64) -> PlaySession {
        PlaySession {
            start,
            end: None,
            profile: "pristine".into(),
            account: Some("A".into()),
            realm: None,
            character: None,
            crashed: false,
        }
    }

    #[test]
    fn sessions_finish_attribute_and_bound() {
        let mut l = SessionLog::default();
        l.begin(sess(1_000));
        assert!(l.finish(1_000, 61_000, false));
        assert!(!l.finish(1_000, 70_000, false), "already closed");
        assert!(!l.finish(5, 6, false), "unknown start");
        assert!(l.attribute(1_000, Some("Thrall".into()), Some("Atherion".into())));
        assert!(l.attribute(1_000, None, None));
        let s = &l.sessions[0];
        assert_eq!(
            (s.end, s.character.as_deref(), s.realm.as_deref()),
            (Some(61_000), Some("Thrall"), Some("Atherion"))
        );
        for i in 0..SESSIONS_KEEP + 5 {
            l.begin(sess(10_000 + i as i64));
        }
        assert_eq!(l.sessions.len(), SESSIONS_KEEP);
        assert_eq!(l.sessions[0].start, 10_005);
    }

    #[test]
    fn summary_counts_known_time_running_and_unknown() {
        let mut l = SessionLog::default();
        l.begin(sess(0));
        l.finish(0, 3_600_000, false); // 1 h
        l.begin(sess(4_000_000)); // launcher quit on Play: unknown
        l.begin(sess(10_000_000)); // running now
        let v = l.summary(Some(10_000_000), 10_600_000);
        assert_eq!(v["totalSec"], 3600 + 600);
        assert_eq!(v["count"], 3);
        assert_eq!(v["unknown"], 1);
        let r = v["recent"].as_array().unwrap();
        assert_eq!(r[0]["start"], 10_000_000, "newest first");
        assert_eq!(r[0]["running"], true);
        assert_eq!(r[1]["running"], false);
        assert_eq!(r[1]["end"], Value::Null);
        assert_eq!(r[2]["end"], 3_600_000);
        let mut many = SessionLog::default();
        for i in 0..25 {
            many.begin(sess(i));
        }
        assert_eq!(
            many.summary(None, 0)["recent"].as_array().unwrap().len(),
            RECENT_SESSIONS
        );
    }

    fn ch(name: &str, logout: Option<&str>, online: bool) -> bb_api_client::Character {
        bb_api_client::Character {
            name: name.into(),
            last_logout: logout.map(str::to_string),
            online,
            ..Default::default()
        }
    }

    #[test]
    fn session_goes_to_the_character_that_logged_out_last() {
        let start = parse_ms("2026-11-17T18:00:00Z").unwrap();
        let chars = [
            ch("Old", Some("2026-11-10T12:00:00Z"), false),
            ch("Alt", Some("2026-11-17T18:20:00Z"), false),
            ch("Main", Some("2026-11-17T19:45:00Z"), false),
            ch("Never", None, false),
        ];
        assert_eq!(character_of_session(&chars, start).as_deref(), Some("Main"));
        // server clock slightly behind the PC
        let skew = [ch("Quick", Some("2026-11-17T17:59:30Z"), false)];
        assert_eq!(character_of_session(&skew, start).as_deref(), Some("Quick"));
        // nobody logged out during the session (e.g. stayed at character select)
        assert_eq!(character_of_session(&chars[..1], start), None);
        // logout not written yet but exactly one character still online
        assert_eq!(
            character_of_session(&[ch("Old", None, false), ch("On", None, true)], start).as_deref(),
            Some("On")
        );
        assert_eq!(
            character_of_session(&[ch("A", None, true), ch("B", None, true)], start),
            None
        );
    }

    #[test]
    fn files_round_trip_through_qol_state() {
        let d = tempfile::tempdir().unwrap();
        let q = QolState::new(&d.path().join("cfg"), &d.path().join("local"));
        q.with_state(|s| ((), s.mark_seen("A", &["news:1".into()])));
        q.with_sessions(|l| {
            l.begin(sess(7));
            ((), true)
        });
        let q2 = QolState::new(&d.path().join("cfg"), &d.path().join("local"));
        assert_eq!(
            q2.with_state(|s| (s.seen_ids("A"), false)),
            (vec!["news:1".to_string()], true)
        );
        assert_eq!(q2.with_sessions(|l| (l.sessions.len(), false)), 1);
        assert!(d.path().join("cfg/launcher-state.json").exists());
        assert!(d.path().join("local/play-sessions.json").exists());
        // a corrupt file starts empty instead of failing the launcher
        std::fs::write(d.path().join("cfg/launcher-state.json"), b"{nope").unwrap();
        let q3 = QolState::new(&d.path().join("cfg"), &d.path().join("local"));
        assert_eq!(q3.with_state(|s| (s.seen_ids("A"), false)), (vec![], false));
    }
}
