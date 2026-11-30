//! T-SET: every settings key — valid values kept, invalid values → default; unknown keys
//! dropped; corrupt file → `settings.json.corrupt-<ts>` + defaults; atomic save.

use serde_json::{Value, json};

use super::*;

#[cfg(windows)]
const LIB: &str = "C:\\Games\\Bronzebeard";
#[cfg(not(windows))]
const LIB: &str = "/home/bob/Games/Bronzebeard";

fn d() -> Defaults {
    Defaults {
        library_root: LIB.into(),
        feed_url: "https://bb.example.ts.net/".into(),
        feed_ca_pin: None,
    }
}

/// (key, valid samples, invalid samples)
fn table() -> Vec<(&'static str, Vec<Value>, Vec<Value>)> {
    let long = "x".repeat(121);
    vec![
        (
            "schemaVersion",
            vec![json!(1)],
            vec![json!(2), json!(0), json!("1"), json!(null)],
        ),
        (
            "language",
            vec![
                json!("en"),
                json!("de"),
                json!("fr"),
                json!("es"),
                json!("ru"),
            ],
            vec![
                json!("it"),
                json!("DE"),
                json!("de-DE"),
                json!(""),
                json!(1),
            ],
        ),
        (
            "languageSelected",
            vec![json!(true), json!(false)],
            vec![json!("true"), json!(1), json!(null)],
        ),
        (
            "startPage",
            vec![json!("home"), json!("news"), json!("addons")],
            vec![json!("settings"), json!("HOME"), json!(3)],
        ),
        (
            "launchBehavior",
            vec![
                json!("close"),
                json!("minimize"),
                json!("tray"),
                json!("keep-open"),
            ],
            vec![json!("exit"), json!(""), json!(null)],
        ),
        ("autoLaunchAfterUpdate", vec![json!(false)], vec![json!(0)]),
        ("rememberLogin", vec![json!(false)], vec![json!("no")]),
        (
            "lastAccountName",
            vec![json!(""), json!("THORGRIM"), json!("a".repeat(32))],
            vec![
                json!("a".repeat(33)),
                json!("has space"),
                json!("tab\t"),
                json!("\u{e9}t\u{e9}"),
                json!(5),
            ],
        ),
        (
            "ascensionHdPatches",
            vec![json!(false)],
            vec![json!("false")],
        ),
        ("clearCacheOnLaunch", vec![json!(true)], vec![json!(1)]),
        ("graphicsCompatibility", vec![json!(true)], vec![json!([])]),
        (
            "disableGraphicsEnhancements",
            vec![json!(true)],
            vec![json!({})],
        ),
        ("fixConfigRealmlist", vec![json!(false)], vec![json!(null)]),
        ("prefillAccountName", vec![json!(true)], vec![json!("yes")]),
        ("autoLogin", vec![json!(false)], vec![json!("on")]),
        ("autoEnterWorld", vec![json!(true)], vec![json!(1)]),
        (
            "extraLaunchArgs",
            vec![
                json!([]),
                json!(["-console"]),
                json!(["-windowed", "-d3d9"]),
            ],
            vec![
                json!(["-console", "-console"]),
                json!(["--evil"]),
                json!(["-console; calc"]),
                json!("-console"),
                json!([1]),
            ],
        ),
        (
            "reducedMotion",
            vec![json!("system"), json!("on"), json!("off")],
            vec![json!(true), json!("auto")],
        ),
        ("sound", vec![json!(false)], vec![json!("off")]),
        (
            "theme",
            vec![json!("system"), json!("dark"), json!("light")],
            vec![json!("blue")],
        ),
        (
            "uiScale",
            vec![json!(0.8), json!(1.0), json!(1.25), json!(1.5)],
            vec![json!(0.79), json!(1.51), json!("1.0"), json!(null)],
        ),
        (
            "channel",
            vec![json!("stable"), json!("test")],
            vec![json!("beta"), json!("STABLE")],
        ),
        (
            "pinnedVersion",
            vec![json!(null), json!("1.0.0"), json!("1.2.3-rc.1")],
            vec![json!("1.0"), json!("latest"), json!(1)],
        ),
        (
            "activeProfile",
            vec![json!("pristine"), json!("hd")],
            vec![json!("ultra"), json!(0)],
        ),
        #[cfg(windows)]
        (
            "profiles",
            vec![
                json!({}),
                json!({"pristine": {"path": "E:\\Games\\Bronzebeard\\pristine", "components": ["addon.questie"]}}),
                json!({"pristine": {"path": "E:\\Games\\BB\\p"}, "hd": {"path": "E:\\Games\\BB\\hd", "components": []}}),
                json!({"pristine": {"path": "E:\\Games\\BB\\p", "gameExe": "Atherion.exe"}}),
                json!({"pristine": {"path": "E:\\Games\\BB\\p", "gameExe": null}}),
            ],
            vec![
                json!({"ultra": {"path": "E:\\Games\\x"}}),
                json!({"pristine": {"path": "relative\\path"}}),
                json!({"pristine": {"path": "E:\\Games\\..\\Windows"}}),
                json!({"pristine": {"path": "E:\\"}}),
                json!({"pristine": {"path": "\\\\server\\share\\x"}}),
                json!({"pristine": {"path": "E:/Games/x"}}),
                json!({"pristine": {"path": format!("E:\\{long}")}}),
                json!({"pristine": {"path": "E:\\Games\\x", "components": ["Bad Id"]}}),
                json!({"pristine": {"path": "E:\\Games\\x", "extra": 1}}),
                json!({"pristine": {"path": "E:\\Games\\x", "gameExe": "cmd.exe"}}),
                json!({"pristine": {"path": "E:\\Games\\x", "gameExe": 64}}),
                json!([]),
            ],
        ),
        #[cfg(windows)]
        (
            "libraryRoot",
            vec![json!("D:\\Games\\Bronzebeard")],
            vec![
                json!("Games"),
                json!("D:\\Games\\"),
                json!("D:\\Ga*mes"),
                json!(null),
            ],
        ),
        #[cfg(not(windows))]
        (
            "profiles",
            vec![
                json!({}),
                json!({"pristine": {"path": "/home/bob/Games/Atherion/Standard", "components": ["addon.questie"]}}),
                json!({"pristine": {"path": "/home/bob/BB/p"}, "hd": {"path": "/home/bob/BB/hd", "components": []}}),
                json!({"pristine": {"path": "/home/bob/BB/p", "gameExe": "Atherion.exe"}}),
                json!({"pristine": {"path": "/home/bob/BB/p", "gameExe": null}}),
            ],
            vec![
                json!({"ultra": {"path": "/home/bob/x"}}),
                json!({"pristine": {"path": "relative/path"}}),
                json!({"pristine": {"path": "/home/bob/../root"}}),
                json!({"pristine": {"path": "/"}}),
                json!({"pristine": {"path": r"E:\Games\x"}}),
                json!({"pristine": {"path": format!("/{long}")}}),
                json!({"pristine": {"path": "/home/bob/x", "components": ["Bad Id"]}}),
                json!({"pristine": {"path": "/home/bob/x", "extra": 1}}),
                json!({"pristine": {"path": "/home/bob/x", "gameExe": "cmd.exe"}}),
                json!({"pristine": {"path": "/home/bob/x", "gameExe": 64}}),
                json!([]),
            ],
        ),
        #[cfg(not(windows))]
        (
            "libraryRoot",
            vec![json!("/home/bob/Games/Atherion")],
            vec![
                json!("Games"),
                json!("/home/bob/Games/"),
                json!("/home/bob/Ga*mes"),
                json!(null),
            ],
        ),
        (
            "feedUrl",
            vec![
                json!(""),
                json!("https://bb.tailnet.ts.net/"),
                json!("https://192.168.1.10:8443/feed/"),
                json!("http://127.0.0.1:8380/"),
                json!("http://192.168.0.32:8380/"),
            ],
            vec![
                json!("http://8.8.8.8/"),
                json!("http://bb.lan/"),
                json!("https://user:pw@bb/"),
                json!("https://bb/?token=x"),
                json!("ftp://x"),
                json!("not a url"),
            ],
        ),
        (
            "apiUrl",
            vec![
                json!(""),
                json!("http://127.0.0.1:8095"),
                json!("https://bb.tailnet.ts.net/api"),
                json!("https://example.org/api/"),
                json!("http://192.168.0.32:8095/"),
                json!("http://100.101.102.103:8095"),
            ],
            vec![
                json!("http://8.8.8.8:8095/"),
                json!("http://bb.lan/"),
                json!("https://user:pw@bb/"),
                json!("https://bb/?token=x"),
                json!("ftp://x"),
                json!(8095),
                json!(null),
            ],
        ),
        (
            "feedCaPin",
            vec![json!(null), json!("ab".repeat(32))],
            vec![json!("AB".repeat(32)), json!("abc"), json!(true)],
        ),
        (
            "realmEndpointOverride",
            vec![
                json!(null),
                json!("192.168.1.20"),
                json!("bb.tailnet.ts.net"),
            ],
            vec![
                json!("bb.example.com:3724"),
                json!("bad host"),
                json!(""),
                json!("a".repeat(254)),
            ],
        ),
        ("autoCheckUpdates", vec![json!(false)], vec![json!(0)]),
        (
            "checkIntervalMinutes",
            vec![json!(15), json!(60), json!(1440)],
            vec![json!(14), json!(1441), json!(60.5), json!(-1)],
        ),
        (
            "maxParallelDownloads",
            vec![json!(1), json!(4), json!(8)],
            vec![json!(0), json!(9), json!("4")],
        ),
        (
            "bandwidthLimitKbps",
            vec![json!(0), json!(256), json!(100000)],
            vec![json!(1), json!(255), json!(-5), json!(20_000_000)],
        ),
        ("allowHardLinks", vec![json!(false)], vec![json!("false")]),
        ("autoUpdateLauncher", vec![json!(false)], vec![json!(null)]),
        ("notifyOnRelease", vec![json!(false)], vec![json!(1)]),
        (
            "logLevel",
            vec![json!("info"), json!("debug"), json!("trace")],
            vec![json!("warn"), json!("DEBUG")],
        ),
        (
            "dismissedNotices",
            vec![json!([]), json!(["addon-cleanup", "notice.1"])],
            vec![json!(["dup", "dup"]), json!(["Has Space"]), json!("x")],
        ),
        (
            "window",
            vec![
                json!({"x": null, "y": null, "w": 1280, "h": 780, "maximized": false}),
                json!({"x": -1900, "y": 20, "w": 1040, "h": 680, "maximized": true}),
                json!({"w": 1600, "h": 900}),
            ],
            vec![
                json!({"x": 0, "y": 0, "w": 800, "h": 600, "maximized": false}),
                json!({"x": 0, "w": 1280, "h": 780}),
                json!({"x": 99999, "y": 0, "w": 1280, "h": 780}),
                json!({"w": 1280}),
                json!({"w": 1280, "h": 780, "z": 1}),
                json!("1280x780"),
            ],
        ),
        ("launchBehaviorAsked", vec![json!(true)], vec![json!("yes")]),
        ("returnOnGameExit", vec![json!(false)], vec![json!(0)]),
        (
            "bandwidthLimitWhilePlayingKbps",
            vec![json!(0), json!(1024)],
            vec![json!(100), json!(-1), json!("1024")],
        ),
        (
            "updateWindow",
            vec![
                json!({"enabled": true, "startHour": 1, "endHour": 7}),
                json!({"enabled": false, "startHour": 22, "endHour": 5}),
            ],
            vec![
                json!({"enabled": true, "startHour": 24, "endHour": 7}),
                json!({"enabled": true, "startHour": 1}),
                json!({"enabled": true, "startHour": 1, "endHour": 2, "x": 1}),
                json!(true),
            ],
        ),
        ("startWithWindows", vec![json!(true)], vec![json!(1)]),
        ("startMinimized", vec![json!(false)], vec![json!(null)]),
        (
            "launchWindowMode",
            vec![
                json!("default"),
                json!("windowed"),
                json!("fullscreen"),
                json!("windowed-fullscreen"),
            ],
            vec![json!("borderless"), json!(1)],
        ),
        (
            "launchResolution",
            vec![json!(""), json!("1920x1080"), json!("3840x2160")],
            vec![
                json!("1920*1080"),
                json!("100x100"),
                json!("big"),
                json!(1080),
            ],
        ),
        (
            "addonSets",
            vec![
                json!({}),
                json!({"raiding": ["addon.questie", "addon.dbm"], "minimal": []}),
            ],
            vec![
                json!({"Bad Name": []}),
                json!({"x": ["dup", "dup"]}),
                json!([]),
            ],
        ),
        (
            "closeBehavior",
            vec![
                json!("ask"),
                json!("close"),
                json!("minimize"),
                json!("tray"),
            ],
            vec![json!("hide"), json!(true)],
        ),
        (
            "fontScale",
            vec![json!(0.8), json!(1.0), json!(1.5)],
            vec![json!(0.5), json!(2), json!("1")],
        ),
        ("backgroundDownloads", vec![json!(false)], vec![json!("no")]),
        ("autoPredownload", vec![json!(false)], vec![json!(1)]),
        (
            "wineRunner",
            vec![
                json!("auto"),
                json!("umu"),
                json!("wine"),
                json!("proton"),
                json!("custom"),
            ],
            vec![json!("lutris"), json!(""), json!(1)],
        ),
        (
            "wineCommand",
            vec![
                json!(""),
                json!("wine"),
                json!("gamemoderun \"/opt/wine ge/bin/wine\""),
            ],
            vec![
                json!("wine\nrm -rf"),
                json!("wine \"open"),
                json!("   "),
                json!("x".repeat(513)),
                json!(null),
            ],
        ),
        (
            "winePrefix",
            vec![json!(""), json!("/home/bob/.wine-atherion")],
            vec![
                json!("relative"),
                json!("/"),
                json!("/home/../etc"),
                json!("/a\tb"),
                json!(1),
            ],
        ),
        ("wineDxvkHudOff", vec![json!(false)], vec![json!("no")]),
    ]
}

#[test]
fn update_window_wraps_midnight() {
    let w = UpdateWindow {
        enabled: true,
        start_hour: 22,
        end_hour: 5,
    };
    assert!(w.allows(23) && w.allows(0) && w.allows(4) && !w.allows(5) && !w.allows(12));
    let w = UpdateWindow {
        enabled: true,
        start_hour: 2,
        end_hour: 6,
    };
    assert!(w.allows(2) && w.allows(5) && !w.allows(6) && !w.allows(1));
    assert!(
        UpdateWindow {
            enabled: false,
            ..w.clone()
        }
        .allows(12)
    );
}

#[test]
fn table_covers_every_key() {
    let keys: Vec<String> = to_value(&Settings::defaults(&d()))
        .as_object()
        .unwrap()
        .keys()
        .cloned()
        .collect();
    let covered: Vec<&str> = table().iter().map(|(k, _, _)| *k).collect();
    for k in &keys {
        assert!(covered.contains(&k.as_str()), "T-SET has no row for {k}");
    }
    assert_eq!(keys.len(), covered.len());
}

/// D-042: the per-profile `gameExe` override is kept as the canonical name; `null` / absent means "follow the
/// release" and is not written back (older launchers keep reading the file).
#[test]
fn profile_game_exe_override() {
    let path = if cfg!(windows) {
        "E:\\Games\\BB\\p"
    } else {
        "/home/bob/BB/p"
    };
    let (s, issues) = sanitize(
        &json!({"profiles": {"pristine": {"path": path, "gameExe": "atherion.EXE"}, "hd": {"path": format!("{path}2")}}}),
        &d(),
    );
    assert!(issues.is_empty(), "{issues:?}");
    assert_eq!(
        s.profiles["pristine"].game_exe,
        Some(bb_manifest::GameExe::Atherion)
    );
    assert_eq!(s.profiles["hd"].game_exe, None);
    let v = to_value(&s);
    assert_eq!(v["profiles"]["pristine"]["gameExe"], json!("Atherion.exe"));
    assert!(v["profiles"]["hd"].get("gameExe").is_none());
    let (s, _) = sanitize(
        &json!({"profiles": {"pristine": {"path": path, "gameExe": null}}}),
        &d(),
    );
    assert_eq!(s.profiles["pristine"].game_exe, None);
    assert!(
        to_value(&s)["profiles"]["pristine"]
            .get("gameExe")
            .is_none()
    );
}

#[test]
fn every_key_valid_kept_invalid_default() {
    let defaults = to_value(&Settings::defaults(&d()));
    for (key, valid, invalid) in table() {
        for v in valid {
            let (s, issues) = sanitize(&json!({ key: v.clone() }), &d());
            assert!(issues.is_empty(), "{key}={v} flagged: {issues:?}");
            let got = to_value(&s)[key].clone();
            if key == "window" {
                // optional sub-keys are filled in
                for (k, x) in v.as_object().unwrap() {
                    assert_eq!(&got[k], x, "{key}.{k}");
                }
            } else if key == "profiles" {
                for (name, p) in v.as_object().unwrap() {
                    assert_eq!(got[name]["path"], p["path"]);
                }
            } else {
                assert_eq!(got, v, "{key} valid value not kept");
            }
        }
        for v in invalid {
            let (s, issues) = sanitize(&json!({ key: v.clone() }), &d());
            assert_eq!(issues, vec![key.to_string()], "{key}={v} not flagged");
            assert_eq!(
                to_value(&s)[key],
                defaults[key],
                "{key}={v} did not fall back to default"
            );
        }
    }
}

#[test]
fn defaults_are_the_spec_values() {
    let s = Settings::defaults(&d());
    assert_eq!(s.launch_behavior, "minimize");
    assert_eq!(s.max_parallel_downloads, 4);
    assert_eq!(s.check_interval_minutes, 60);
    assert_eq!(
        s.window,
        WindowGeom {
            x: None,
            y: None,
            w: 1280,
            h: 780,
            maximized: false
        }
    );
    assert_eq!(s.library_root, LIB);
    assert_eq!(s.feed_url, "https://bb.example.ts.net/");
    // defaults sanitise to themselves
    let (again, issues) = sanitize(&to_value(&s), &d());
    assert!(issues.is_empty(), "{issues:?}");
    assert_eq!(again, s);
}

#[test]
fn unknown_keys_dropped_and_secrets_never_stored() {
    let raw = json!({"channel": "test", "feedToken": "SECRET", "password": "hunter2", "future": 1});
    let (s, issues) = sanitize(&raw, &d());
    assert_eq!(s.channel, "test");
    assert_eq!(issues.len(), 3);
    let out = serde_json::to_string(&s).unwrap();
    assert!(!out.contains("SECRET") && !out.contains("hunter2") && !out.contains("future"));
}

#[test]
fn missing_file_gives_defaults_without_backup() {
    let t = tempfile::tempdir().unwrap();
    let p = t.path().join("settings.json");
    let (s, r) = load(&p, &d());
    assert_eq!(s, Settings::defaults(&d()));
    assert!(r.corrupt_backup.is_none() && r.issues.is_empty());
}

#[test]
fn corrupt_file_is_backed_up_and_defaults_used() {
    for bad in [
        &b"{ not json"[..],
        b"[1,2,3]",
        b"\"string\"",
        b"",
        b"\xff\xfe",
    ] {
        let t = tempfile::tempdir().unwrap();
        let p = t.path().join("settings.json");
        std::fs::write(&p, bad).unwrap();
        let (s, r) = load(&p, &d());
        assert_eq!(s, Settings::defaults(&d()));
        let b = r.corrupt_backup.expect("backup written");
        let name = b.file_name().unwrap().to_string_lossy().to_string();
        assert!(name.starts_with("settings.json.corrupt-"), "{name}");
        assert_eq!(
            std::fs::read(&b).unwrap(),
            bad,
            "backup keeps the original bytes"
        );
        // a second corrupt load does not overwrite the first backup
        let (_, r2) = load(&p, &d());
        assert_ne!(r2.corrupt_backup.unwrap(), b);
    }
}

#[test]
fn save_sanitises_roundtrips_and_is_atomic() {
    let t = tempfile::tempdir().unwrap();
    let p = t.path().join("Launcher").join("settings.json");
    let raw = json!({"channel": "test", "maxParallelDownloads": 99, "uiScale": 1.25, "token": "x"});
    let (s, issues) = save(&p, &raw, &d()).unwrap();
    assert_eq!(s.channel, "test");
    assert_eq!(
        s.max_parallel_downloads, 4,
        "invalid value saved as default"
    );
    assert_eq!(issues.len(), 2);
    let (back, r) = load(&p, &d());
    assert_eq!(back, s);
    assert!(r.issues.is_empty());
    assert!(!p.with_extension("json.tmp").exists());
    let text = std::fs::read_to_string(&p).unwrap();
    assert!(!text.contains("token"));
}

#[test]
fn partial_file_keeps_valid_keys() {
    let t = tempfile::tempdir().unwrap();
    let p = t.path().join("settings.json");
    std::fs::write(
        &p,
        br#"{"channel":"test","maxParallelDownloads":"lots","launchBehavior":"tray"}"#,
    )
    .unwrap();
    let (s, r) = load(&p, &d());
    assert_eq!(s.channel, "test");
    assert_eq!(s.launch_behavior, "tray");
    assert_eq!(s.max_parallel_downloads, 4);
    assert_eq!(r.issues, vec!["maxParallelDownloads"]);
    assert!(r.corrupt_backup.is_none());
}

#[test]
fn merged_patch_from_ui() {
    let base = Settings::defaults(&d());
    let v = merged(&base, &json!({"channel": "test"}));
    let (s, issues) = sanitize(&v, &d());
    assert!(issues.is_empty());
    assert_eq!(s.channel, "test");
    assert_eq!(s.launch_behavior, base.launch_behavior);
}
