//! `atherion://` deep links (website / Discord → the launcher at the right place).
//!
//! The scheme is declared in `tauri.conf.json` (`plugins.deep-link.desktop.schemes`); the Tauri NSIS bundler writes
//! `HKCU\Software\Classes\atherion` at install time and the uninstaller deletes it again when it still points at this
//! install. Windows starts a new process with the URL as its only argument: on a cold start `tauri-plugin-deep-link`
//! reads it from argv, on a second launch `tauri-plugin-single-instance` (feature `deep-link`) forwards the argv of
//! the new process to the running one. Both paths end in [`handle`].
//!
//! Only these links are accepted (anything else is logged and ignored, nothing reaches the UI):
//!
//! | link | UI |
//! |---|---|
//! | `atherion://armory/<name>` | Armory, character searched + selected, 3D view (`name` = 2-12 ASCII letters) |
//! | `atherion://shop/<sku>` | Shop offer (`sku` = `[a-z0-9-]{1,64}`) |
//! | `atherion://news/<id>` | News article (`id` = `[a-z0-9-]{1,64}`) |
//! | `atherion://play` | Game page |
//! | `atherion://talents/<code>` | Talent Builder with that build (`code` = a bb-model `talentcalc` build code, e.g. `1-3052-55.45`) |
//!
//! One trailing `/` is tolerated (some browsers add it); a query, fragment, user, port or extra path segment is not.
//! The accepted link is kept as "pending" (the UI takes it with `deep_link_take` once it has loaded, so a cold start
//! is not lost) and emitted as the typed event [`EVENT`] for a window that is already running.

use std::sync::Mutex;

use serde::Serialize;
use tauri::{AppHandle, Emitter, Manager};

/// URL scheme (also in tauri.conf.json `plugins.deep-link.desktop.schemes`).
pub const SCHEME: &str = "atherion";
/// Event the UI listens to; payload = [`DeepLink`].
pub const EVENT: &str = "deep-link";
/// Longest raw link looked at (`atherion://talents/` + a build code of up to 109 characters; shop/news links are 81 at most).
pub const MAX_LEN: usize = 128;

/// A validated deep link, serialised as `{ "kind": "armory", "name": "Thorgrim" }` etc.
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
#[serde(tag = "kind", rename_all = "camelCase")]
pub enum DeepLink {
    Armory { name: String },
    Shop { sku: String },
    News { id: String },
    Play,
    Talents { code: String },
}

/// Why a link was ignored (logged only).
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Rejected {
    TooLong,
    NotAUrl,
    WrongScheme,
    Extras,
    UnknownTarget,
    BadArgument,
}

fn slug_ok(s: &str) -> bool {
    (1..=64).contains(&s.len())
        && s.bytes()
            .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-')
}

/// Character names: ASCII letters only, 2-12 (the realm's name rule); returned as `Thorgrim` (first letter upper).
fn character_name(s: &str) -> Option<String> {
    if !(2..=12).contains(&s.len()) || !s.bytes().all(|b| b.is_ascii_alphabetic()) {
        return None;
    }
    let lower = s.to_ascii_lowercase();
    Some(lower[..1].to_ascii_uppercase() + &lower[1..])
}

/// Strict parser for one `atherion://…` link.
pub fn parse(raw: &str) -> Result<DeepLink, Rejected> {
    if raw.len() > MAX_LEN {
        return Err(Rejected::TooLong);
    }
    let url = url::Url::parse(raw).map_err(|_| Rejected::NotAUrl)?;
    if url.scheme() != SCHEME {
        return Err(Rejected::WrongScheme);
    }
    if url.query().is_some()
        || url.fragment().is_some()
        || !url.username().is_empty()
        || url.password().is_some()
        || url.port().is_some()
    {
        return Err(Rejected::Extras);
    }
    let target = url.host_str().ok_or(Rejected::UnknownTarget)?;
    let path = url.path();
    let path = path.strip_suffix('/').unwrap_or(path);
    let arg = match path.strip_prefix('/') {
        Some(a) => Some(a),
        None if path.is_empty() => None,
        None => return Err(Rejected::BadArgument),
    };
    match (target, arg) {
        ("play", None) => Ok(DeepLink::Play),
        ("armory", Some(a)) => character_name(a)
            .map(|name| DeepLink::Armory { name })
            .ok_or(Rejected::BadArgument),
        ("shop", Some(a)) if slug_ok(a) => Ok(DeepLink::Shop { sku: a.to_string() }),
        ("news", Some(a)) if slug_ok(a) => Ok(DeepLink::News { id: a.to_string() }),
        ("talents", Some(a)) if bb_model::talentcalc::decode(a).is_ok() => Ok(DeepLink::Talents {
            code: a.to_string(),
        }),
        ("play" | "armory" | "shop" | "news" | "talents", _) => Err(Rejected::BadArgument),
        _ => Err(Rejected::UnknownTarget),
    }
}

/// The link received last that the UI has not taken yet.
#[derive(Default)]
pub struct DeepLinkState {
    pending: Mutex<Option<DeepLink>>,
}

/// Validates the links of one activation; the last valid one is kept as pending, emitted, and the window is shown.
pub fn handle(app: &AppHandle, urls: &[url::Url]) {
    let mut accepted = None;
    for u in urls {
        match parse(u.as_str()) {
            Ok(l) => {
                tracing::info!(link = ?l, "deep link accepted");
                accepted = Some(l);
            }
            // the raw link is attacker-controlled text: log a bounded prefix only
            Err(why) => {
                let shown: String = u.as_str().chars().take(MAX_LEN).collect();
                tracing::warn!(reason = ?why, url = %shown, "deep link ignored")
            }
        }
    }
    let Some(link) = accepted else { return };
    *app.state::<DeepLinkState>()
        .pending
        .lock()
        .expect("deep link lock") = Some(link.clone());
    if let Some(w) = app.get_webview_window("main") {
        let _ = w.unminimize();
        let _ = w.show();
        let _ = w.set_focus();
        let _ = w.emit(EVENT, &link);
    }
}

/// The pending link (cold start, or one the UI has not handled yet); clears it.
#[tauri::command]
pub fn deep_link_take(state: tauri::State<'_, DeepLinkState>) -> Option<DeepLink> {
    state.pending.lock().expect("deep link lock").take()
}

#[cfg(test)]
mod tests {
    use super::{DeepLink, Rejected, parse};

    #[test]
    fn accepts_the_four_links() {
        assert_eq!(
            parse("atherion://armory/Thorgrim"),
            Ok(DeepLink::Armory {
                name: "Thorgrim".into()
            })
        );
        assert_eq!(
            parse("atherion://armory/tHORGRIM/"),
            Ok(DeepLink::Armory {
                name: "Thorgrim".into()
            }),
            "case normalised, one trailing slash tolerated"
        );
        assert_eq!(
            parse("atherion://shop/mount-big-battle-bear"),
            Ok(DeepLink::Shop {
                sku: "mount-big-battle-bear".into()
            })
        );
        assert_eq!(
            parse("atherion://news/patch-1-2"),
            Ok(DeepLink::News {
                id: "patch-1-2".into()
            })
        );
        assert_eq!(parse("atherion://play"), Ok(DeepLink::Play));
        assert_eq!(parse("atherion://play/"), Ok(DeepLink::Play));
        assert_eq!(
            parse("ATHERION://play"),
            Ok(DeepLink::Play),
            "scheme is case-insensitive"
        );
        assert!(parse(&format!("atherion://armory/{}", "A".repeat(12))).is_ok());
        assert!(parse(&format!("atherion://shop/{}", "a".repeat(64))).is_ok());
        assert_eq!(
            parse("atherion://talents/1-3052-55.45"),
            Ok(DeepLink::Talents {
                code: "1-3052-55.45".into()
            })
        );
        assert_eq!(
            parse("atherion://talents/11/"),
            Ok(DeepLink::Talents { code: "11".into() })
        );
    }

    #[test]
    fn rejects_bad_talent_codes() {
        for c in ["", "6-55", "1-5a", "1-5.61", "1-1-1-1-1", "1%2D5", "1-5/x"] {
            assert!(parse(&format!("atherion://talents/{c}")).is_err(), "{c}");
        }
        assert_eq!(parse("atherion://talents"), Err(Rejected::BadArgument));
        assert_eq!(
            parse(&format!("atherion://talents/1-{}", "5".repeat(120))),
            Err(Rejected::TooLong)
        );
    }

    #[test]
    fn rejects_bad_character_names() {
        for n in [
            "",
            "T",
            "Thorgrimthorg",
            "Thor1",
            "Thor-grim",
            "Th%C3%B6r",
            "Thör",
            "Thor grim",
            "Thor%20",
        ] {
            let r = parse(&format!("atherion://armory/{n}"));
            assert!(r.is_err(), "{n:?} -> {r:?}");
        }
        assert_eq!(parse("atherion://armory"), Err(Rejected::BadArgument));
        assert_eq!(
            parse("atherion://armory/Thorgrim/gear"),
            Err(Rejected::BadArgument)
        );
    }

    #[test]
    fn rejects_bad_slugs() {
        for s in [
            "",
            "Mount",
            "mount_bear",
            "mount.bear",
            "a/b",
            "%2e%2e",
            "..",
            "mount bear",
        ] {
            assert!(
                parse(&format!("atherion://shop/{s}")).is_err(),
                "shop {s:?}"
            );
            assert!(
                parse(&format!("atherion://news/{s}")).is_err(),
                "news {s:?}"
            );
        }
        assert!(parse(&format!("atherion://shop/{}", "a".repeat(65))).is_err());
        assert_eq!(parse("atherion://play/now"), Err(Rejected::BadArgument));
    }

    #[test]
    fn rejects_other_schemes_targets_and_extras() {
        assert_eq!(parse("https://armory/Thorgrim"), Err(Rejected::WrongScheme));
        assert_eq!(parse("bronzebeard://play"), Err(Rejected::WrongScheme));
        assert_eq!(parse("atherion:play"), Err(Rejected::UnknownTarget));
        assert_eq!(parse("atherion://settings"), Err(Rejected::UnknownTarget));
        assert_eq!(
            parse("atherion://Armory/Thorgrim"),
            Err(Rejected::UnknownTarget)
        );
        assert_eq!(parse("atherion://play?x=1"), Err(Rejected::Extras));
        assert_eq!(parse("atherion://play#x"), Err(Rejected::Extras));
        assert_eq!(parse("atherion://u:p@play"), Err(Rejected::Extras));
        assert_eq!(parse("atherion://play:80"), Err(Rejected::Extras));
        assert_eq!(parse("not a url"), Err(Rejected::NotAUrl));
        assert_eq!(parse("--minimized"), Err(Rejected::NotAUrl));
        assert_eq!(
            parse(&format!("atherion://news/{}", "a".repeat(200))),
            Err(Rejected::TooLong)
        );
    }

    #[test]
    fn serialises_as_tagged_event_payload() {
        let v = |l: DeepLink| serde_json::to_value(l).unwrap();
        assert_eq!(
            v(DeepLink::Armory {
                name: "Thorgrim".into()
            }),
            serde_json::json!({"kind": "armory", "name": "Thorgrim"})
        );
        assert_eq!(v(DeepLink::Play), serde_json::json!({"kind": "play"}));
        assert_eq!(
            v(DeepLink::Shop { sku: "x".into() }),
            serde_json::json!({"kind": "shop", "sku": "x"})
        );
        assert_eq!(
            v(DeepLink::News { id: "n".into() }),
            serde_json::json!({"kind": "news", "id": "n"})
        );
        assert_eq!(
            v(DeepLink::Talents { code: "1-5".into() }),
            serde_json::json!({"kind": "talents", "code": "1-5"})
        );
    }

    /// The installer registers the scheme only if tauri.conf.json declares it for the deep-link plugin (the Tauri NSIS
    /// bundler reads `plugins.deep-link.desktop`), and when an NSIS build exists its script writes and removes the key.
    #[test]
    fn scheme_declared_for_the_installer() {
        let conf: serde_json::Value =
            serde_json::from_str(include_str!("../tauri.conf.json")).unwrap();
        assert_eq!(
            conf["plugins"]["deep-link"]["desktop"]["schemes"],
            serde_json::json!([super::SCHEME])
        );
        let nsi = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../target/release/nsis/x64/installer.nsi");
        let Ok(text) = std::fs::read_to_string(&nsi) else {
            eprintln!("no NSIS build at {}; config checked only", nsi.display());
            return;
        };
        let key = r#""Software\Classes\atherion"#;
        assert!(
            text.contains(&format!(r#"WriteRegStr SHCTX {key}\shell\open\command""#)),
            "installer.nsi does not register the scheme"
        );
        assert!(
            text.contains(&format!("DeleteRegKey SHCTX {key}\"")),
            "uninstaller does not remove the scheme"
        );
    }
}
