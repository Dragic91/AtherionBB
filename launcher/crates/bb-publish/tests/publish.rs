//! T-PUB (build / dry-run / diff / promote / rollback / verify / gc, validation refusals) and
//! T-ROLL (rollback republish passes anti-rollback; lower sequence refused). Synthetic data only.

use std::path::{Path, PathBuf};

use bb_publish::PublishError;
use bb_publish::build::{BuildOptions, build, prepare};
use bb_publish::feeddir::{FeedDir, Signer};
use bb_publish::mpq::FakeMpq;
use bb_publish::ops;
use bb_testkit::{det_bytes, sha256_hex, write_tree};
use bb_update::trust::{Request, TrustStore, accept};

struct Env {
    _d: tempfile::TempDir,
    root: PathBuf,
    feed: PathBuf,
    signer: Signer,
}

impl Env {
    fn keys(&self) -> bb_sign::TrustedKeys {
        let mut t = bb_sign::TrustedKeys::new();
        t.insert(&self.signer.key_id, self.signer.key.verifying_key());
        t
    }
    fn fd(&self) -> FeedDir {
        FeedDir::new(&self.feed)
    }
    fn opts(&self, dry: bool) -> BuildOptions<'_> {
        BuildOptions {
            feed: &self.feed,
            dry_run: dry,
            public: false,
            signer: Some(&self.signer),
            mpq: Some(&FakeMpq),
            now: Some("2026-11-11T12:00:00Z".into()),
            go_live: None,
        }
    }
    fn toml(&self, name: &str, body: &str) -> PathBuf {
        let p = self.root.join(name);
        std::fs::write(&p, body).unwrap();
        p
    }
    fn build(&self, toml: &Path) -> Result<bb_publish::build::Prepared, PublishError> {
        build(toml, &self.opts(false))
    }
}

const DBC_A: &[u8] = b"synthetic Spell.dbc";
const DBC_B: &[u8] = b"synthetic Item.dbc";

fn env() -> Env {
    let d = tempfile::tempdir().unwrap();
    let root = d.path().to_path_buf();
    write_tree(
        &root.join("client"),
        &[
            ("Ascension.exe", det_bytes(1, 4000)),
            ("Extensions.dll", det_bytes(2, 3000)),
            ("Data/common.MPQ", det_bytes(3, 8000)),
            ("Data/enUS/locale.MPQ", det_bytes(4, 2000)),
            ("WTF/Config.wtf", b"SET realmList \"x\"".to_vec()),
            ("Logs/old.txt", b"log".to_vec()),
            ("Data/enUS/realmlist.wtf", b"set realmlist x".to_vec()),
            ("MemoryBridge.log", b"runtime".to_vec()),
            ("CLIENT-RELEASE.json", b"{}".to_vec()),
        ],
    );
    write_tree(
        &root.join("overlay"),
        &[
            ("Ascension.exe", det_bytes(10, 4100)),
            (
                "Data/patch-BB.MPQ",
                FakeMpq::bytes(&[("Interface\\FrameXML\\x.lua", "00")]),
            ),
        ],
    );
    write_tree(
        &root.join("hd"),
        &[
            (
                "Data/Patch-ZZ20.MPQ",
                FakeMpq::bytes(&[("Textures\\a.blp", "00")]),
            ),
            ("dxvk.conf", b"dxvk.hud = 0".to_vec()),
        ],
    );
    write_tree(
        &root.join("addons/Questie"),
        &[
            ("Questie.toc", b"## Title: Questie".to_vec()),
            ("Questie.lua", b"-- q".to_vec()),
        ],
    );
    write_tree(
        &root.join("dbc"),
        &[("Spell.dbc", DBC_A.to_vec()), ("Item.dbc", DBC_B.to_vec())],
    );
    let feed = root.join("feed");
    let signer = Signer {
        key: bb_sign::generate_key(),
        key_id: "bb-feed-test".into(),
    };
    Env {
        _d: d,
        root,
        feed,
        signer,
    }
}

fn release_toml(version: &str, channel: &str, extra_top: &str, extra: &str) -> String {
    format!(
        r#"schema = 1
version = "{version}"
channel = "{channel}"
minimumLauncherVersion = "0.1.0"
clearCache = true
notes = "Release {version}"
dbc_dir = "dbc"
{extra_top}

[requires]
dbcSet = "auto"
serverCore = "4c45493"

[[layer]]
source = "client"
origin = "client"
exclude = ["WTF/**", "Cache/**", "Logs/**", "**/realmlist.wtf", "CLIENT-RELEASE.json"]

[[layer]]
source = "overlay"
origin = "own"

[[layer]]
source = "hd"
origin = "thirdparty"
profile = ["hd"]

[modes]
"Ascension.exe" = "required"
"Extensions.dll" = "required"
"dxvk.conf" = {{ mode = "user-editable", linkable = false }}

[[component]]
id = "addon.questie"
title = "Questie"
source = "addons/Questie"
origin = "thirdparty"
target = "Interface/AddOns/Questie"
{extra}
"#
    )
}

fn err_text(r: Result<bb_publish::build::Prepared, PublishError>) -> (i32, String) {
    match r {
        Ok(_) => panic!("expected refusal"),
        Err(e) => (e.exit_code(), e.to_string()),
    }
}

#[test]
fn build_writes_objects_release_history_channel_and_verifies() {
    let e = env();
    let t = e.toml("r1.toml", &release_toml("1.0.0", "test", "", ""));
    let p = e.build(&t).unwrap();
    let m = &p.manifest;
    let paths: Vec<&str> = m.files.iter().map(|f| f.path.as_str()).collect();
    assert_eq!(
        paths,
        vec![
            "Ascension.exe",
            "Data/Patch-ZZ20.MPQ",
            "Data/common.MPQ",
            "Data/enUS/locale.MPQ",
            "Data/patch-BB.MPQ",
            "Extensions.dll",
            "Interface/AddOns/Questie/Questie.lua",
            "Interface/AddOns/Questie/Questie.toc",
            "dxvk.conf",
        ]
    );
    // overlay overrides the client exe; excluded and runtime-log files are gone
    let exe = &m.files[0];
    assert_eq!(exe.sha256, sha256_hex(&det_bytes(10, 4100)));
    assert_eq!(exe.origin, bb_manifest::Origin::Own);
    assert_eq!(exe.mode, Some(bb_manifest::Mode::Required));
    assert_eq!(p.report.overrides.len(), 1);
    assert_eq!(p.report.dropped_logs, vec!["MemoryBridge.log"]);
    let dx = m.files.iter().find(|f| f.path == "dxvk.conf").unwrap();
    assert_eq!(dx.mode, Some(bb_manifest::Mode::UserEditable));
    assert_eq!(dx.linkable, Some(false));
    assert_eq!(dx.profile.as_deref(), Some(&["hd".to_string()][..]));
    let q = m
        .files
        .iter()
        .find(|f| f.path.ends_with("Questie.toc"))
        .unwrap();
    assert!(q.optional && q.component.as_deref() == Some("addon.questie"));
    assert_eq!(m.sequence, 1);
    assert!(m.requires.dbc_set.as_ref().is_some_and(|s| s.len() == 64));
    assert_eq!(p.report.origins["client"].files, 3);
    assert_eq!(p.report.new_objects, 9);
    assert_eq!(
        p.report.mpq_listings.len(),
        2,
        "own + hd MPQs listed in the report"
    );

    let fd = e.fd();
    for f in &m.files {
        assert!(fd.has_object(&f.sha256, f.size));
    }
    assert!(e.feed.join("releases/1.0.0/manifest.json.sig").exists());
    assert!(e.feed.join("history/test/00000001.json").exists());
    let ch = std::fs::read(e.feed.join("channels/test.json")).unwrap();
    let sig = std::fs::read(e.feed.join("channels/test.json.sig")).unwrap();
    let got = accept(
        &ch,
        &sig,
        &e.keys(),
        Request::Channel("test"),
        &mut TrustStore::default(),
        time::OffsetDateTime::now_utc(),
    )
    .unwrap();
    assert_eq!(&got, m);
    let r = ops::verify(&fd, &e.keys(), true).unwrap();
    r.result().unwrap();
    assert_eq!(r.manifests, 3);
    assert_eq!(r.objects_checked, 9);
}

#[test]
fn dry_run_writes_nothing_and_reports_uploads() {
    let e = env();
    let t = e.toml("r1.toml", &release_toml("1.0.0", "test", "", ""));
    let p = prepare(&t, &e.opts(true)).unwrap();
    assert!(p.report.dry_run);
    assert_eq!(p.report.new_objects, 9);
    assert!(p.report.new_object_bytes > 0);
    assert!(!e.feed.exists(), "dry run must not create the feed");
    // a real run reports the same numbers
    let r = e.build(&t).unwrap();
    assert_eq!(r.report.new_objects, p.report.new_objects);
    assert_eq!(r.report.new_object_bytes, p.report.new_object_bytes);
}

#[test]
fn second_release_uploads_only_new_hashes_and_diff_shows_changes() {
    let e = env();
    e.build(&e.toml("r1.toml", &release_toml("1.0.0", "test", "", "")))
        .unwrap();
    std::fs::write(
        e.root.join("overlay/Data/patch-BB.MPQ"),
        FakeMpq::bytes(&[("Interface\\FrameXML\\y.lua", "01")]),
    )
    .unwrap();
    std::fs::write(e.root.join("overlay/BBReadme.txt"), b"new").unwrap();
    std::fs::remove_dir_all(e.root.join("addons/Questie")).unwrap();
    std::fs::create_dir_all(e.root.join("addons/Questie")).unwrap();
    std::fs::write(
        e.root.join("addons/Questie/Questie.toc"),
        b"## Title: Questie",
    )
    .unwrap();
    let t2 = e.toml("r2.toml", &release_toml("1.1.0", "test", "", ""));
    let dry = prepare(&t2, &e.opts(true)).unwrap();
    let d = ops::diff(
        &e.fd(),
        e.fd().channel("test").unwrap().as_ref(),
        &dry.manifest,
    );
    assert_eq!(d.added, vec!["BBReadme.txt"]);
    assert_eq!(d.changed, vec!["Data/patch-BB.MPQ"]);
    assert_eq!(d.removed, vec!["Interface/AddOns/Questie/Questie.lua"]);
    let p = e.build(&t2).unwrap();
    assert_eq!(p.report.new_objects, 2);
    assert_eq!(p.manifest.sequence, 2);
    assert_eq!(p.manifest.previous_version.as_deref(), Some("1.0.0"));
    let d2 = ops::diff(
        &e.fd(),
        e.fd().release("1.0.0").unwrap().as_ref(),
        &p.manifest,
    );
    assert_eq!(d2.new_object_bytes, 0, "objects are uploaded now");
    ops::verify(&e.fd(), &e.keys(), false)
        .unwrap()
        .result()
        .unwrap();
}

#[test]
fn version_rules() {
    let e = env();
    e.build(&e.toml("r1.toml", &release_toml("1.0.0", "test", "", "")))
        .unwrap();
    let (code, msg) = err_text(e.build(&e.toml("r0.toml", &release_toml("0.9.0", "test", "", ""))));
    assert_eq!(code, 1);
    assert!(msg.contains("not greater"), "{msg}");
    let (_, msg) = err_text(e.build(&e.toml("r1b.toml", &release_toml("1.0.0", "test", "", ""))));
    assert!(msg.contains("not greater"), "{msg}");
    // same version on another channel still collides with releases/<v>
    let (_, msg) = err_text(e.build(&e.toml("r1s.toml", &release_toml("1.0.0", "stable", "", ""))));
    assert!(msg.contains("already exists"), "{msg}");
}

#[test]
fn public_mode_refuses_non_own() {
    let e = env();
    let t = e.toml("r1.toml", &release_toml("1.0.0", "test", "", ""));
    let mut o = e.opts(true);
    o.public = true;
    let (code, msg) = err_text(prepare(&t, &o));
    assert_eq!(code, 1);
    assert!(msg.contains("--public refuses"), "{msg}");
    // an own-only release passes --public
    let own = r#"schema = 1
version = "1.0.0"
channel = "test"
[[layer]]
source = "overlay"
origin = "own"
[[layer]]
source = "ownbase"
origin = "own"
"#;
    write_tree(
        &e.root.join("ownbase"),
        &[("Extensions.dll", b"ours".to_vec())],
    );
    let t = e.toml("own.toml", own);
    prepare(&t, &o).unwrap();
}

#[test]
fn protected_paths_refused_unless_excluded() {
    let e = env();
    let body = release_toml("1.0.0", "test", "", "").replace(
        r#"exclude = ["WTF/**", "Cache/**", "Logs/**", "**/realmlist.wtf", "CLIENT-RELEASE.json"]"#,
        r#"exclude = ["Logs/**", "**/realmlist.wtf", "CLIENT-RELEASE.json"]"#,
    );
    let (code, msg) = err_text(prepare(&e.toml("r.toml", &body), &e.opts(true)));
    assert_eq!(code, 1);
    assert!(msg.contains("WTF/Config.wtf"), "{msg}");
    write_tree(&e.root.join("overlay"), &[(".hidden/x", b"x".to_vec())]);
    let (_, msg) = err_text(prepare(
        &e.toml("r2.toml", &release_toml("1.0.0", "test", "", "")),
        &e.opts(true),
    ));
    assert!(msg.contains(".hidden"), "{msg}");
}

#[test]
fn missing_required_files_refused() {
    let e = env();
    let body = r#"schema = 1
version = "1.0.0"
channel = "test"
[[layer]]
source = "overlay"
origin = "own"
"#;
    let (_, msg) = err_text(prepare(&e.toml("r.toml", body), &e.opts(true)));
    assert!(msg.contains("Extensions.dll"), "{msg}");
}

/// D-042: `gameExe = "Atherion.exe"` in the release definition lands in the signed manifest; the 64-bit exe comes
/// from its own overlay layer (origin `client`, so `--public` refuses it); the release must then contain Atherion.exe,
/// and a release without the key leaves the field out (launchers start Ascension.exe).
#[test]
fn game_exe_reaches_the_manifest_and_is_checked() {
    let e = env();
    write_tree(
        &e.root.join("atherion64"),
        &[("Atherion.exe", det_bytes(64, 5000))],
    );
    let layer = "\n[[layer]]\nsource = \"atherion64\"\norigin = \"client\"\n";
    let body = release_toml("1.0.0", "test", r#"gameExe = "Atherion.exe""#, layer).replace(
        "\"Extensions.dll\" = \"required\"",
        "\"Extensions.dll\" = \"required\"\n\"Atherion.exe\" = \"required\"",
    );
    let p = prepare(&e.toml("ath.toml", &body), &e.opts(true)).unwrap();
    assert_eq!(p.manifest.game_exe, Some(bb_manifest::GameExe::Atherion));
    let f = p
        .manifest
        .files
        .iter()
        .find(|f| f.path == "Atherion.exe")
        .expect("Atherion.exe shipped");
    assert_eq!(f.sha256, sha256_hex(&det_bytes(64, 5000)));
    assert_eq!(f.origin, bb_manifest::Origin::Client);
    assert_eq!(f.mode, Some(bb_manifest::Mode::Required));
    // the 32-bit client stays in the transition release (rollback = switch the exe back)
    assert!(p.manifest.files.iter().any(|f| f.path == "Ascension.exe"));
    assert!(p.manifest.files.iter().any(|f| f.path == "Extensions.dll"));
    assert!(
        String::from_utf8(p.manifest.to_json_bytes())
            .unwrap()
            .contains("\"gameExe\": \"Atherion.exe\"")
    );
    let mut o = e.opts(true);
    o.public = true;
    let (_, msg) = err_text(prepare(&e.toml("ath-pub.toml", &body), &o));
    assert!(msg.contains("--public refuses"), "{msg}");

    // selected but not shipped: refused
    let missing = release_toml("1.0.0", "test", r#"gameExe = "Atherion.exe""#, "");
    let (code, msg) = err_text(prepare(&e.toml("ath-miss.toml", &missing), &e.opts(true)));
    assert_eq!(code, 1);
    assert!(msg.contains("Atherion.exe"), "{msg}");
    // an unknown exe name is refused by the definition parser
    let bad = release_toml("1.0.0", "test", r#"gameExe = "cmd.exe""#, "");
    assert!(prepare(&e.toml("bad.toml", &bad), &e.opts(true)).is_err());
    // no key: no field, Ascension.exe
    let def = prepare(
        &e.toml("def.toml", &release_toml("1.0.0", "test", "", layer)),
        &e.opts(true),
    )
    .unwrap();
    assert_eq!(def.manifest.game_exe, None);
    assert!(
        !String::from_utf8(def.manifest.to_json_bytes())
            .unwrap()
            .contains("gameExe")
    );
}

#[test]
fn addon_rules_and_component_cycles() {
    let e = env();
    write_tree(
        &e.root.join("overlay"),
        &[(
            "Interface/AddOns/BBCore/BBCore.toc",
            b"## Title: BB".to_vec(),
        )],
    );
    let (_, msg) = err_text(prepare(
        &e.toml("r.toml", &release_toml("1.0.0", "test", "", "")),
        &e.opts(true),
    ));
    assert!(msg.contains("core_addons"), "{msg}");
    let p = prepare(
        &e.toml(
            "r2.toml",
            &release_toml("1.0.0", "test", r#"core_addons = ["BBCore"]"#, ""),
        ),
        &e.opts(true),
    )
    .unwrap();
    assert!(
        p.manifest
            .files
            .iter()
            .any(|f| f.path == "Interface/AddOns/BBCore/BBCore.toc" && !f.optional)
    );
    write_tree(
        &e.root.join("addons/Other"),
        &[("Other.toc", b"x".to_vec())],
    );
    let cyc = r#"dependsOn = ["addon.other"]

[[component]]
id = "addon.other"
title = "Other"
source = "addons/Other"
origin = "thirdparty"
target = "Interface/AddOns/Other"
dependsOn = ["addon.questie"]
"#;
    let (_, msg) = err_text(prepare(
        &e.toml(
            "r3.toml",
            &release_toml("1.0.0", "test", r#"core_addons = ["BBCore"]"#, cyc),
        ),
        &e.opts(true),
    ));
    assert!(msg.contains("cycle"), "{msg}");
}

#[test]
fn profile_layer_may_not_shadow_shared_file() {
    let e = env();
    write_tree(
        &e.root.join("hd"),
        &[("Data/common.MPQ", FakeMpq::bytes(&[]))],
    );
    let (_, msg) = err_text(prepare(
        &e.toml("r.toml", &release_toml("1.0.0", "test", "", "")),
        &e.opts(true),
    ));
    assert!(msg.contains("profile-restricted"), "{msg}");
}

#[test]
fn mpq_dbc_rules() {
    let e = env();
    // HD MPQ with DBFilesClient\ entries → refused
    std::fs::write(
        e.root.join("hd/Data/Patch-ZZ20.MPQ"),
        FakeMpq::bytes(&[("DBFilesClient\\Spell.dbc", "00")]),
    )
    .unwrap();
    let (code, msg) = err_text(prepare(
        &e.toml("r.toml", &release_toml("1.0.0", "test", "", "")),
        &e.opts(true),
    ));
    assert_eq!(code, 1);
    assert!(msg.contains("DBFilesClient"), "{msg}");
    std::fs::write(e.root.join("hd/Data/Patch-ZZ20.MPQ"), FakeMpq::bytes(&[])).unwrap();
    // own MPQ whose DBC equals the server DataDir → ok
    let a = sha256_hex(DBC_A);
    std::fs::write(
        e.root.join("overlay/Data/patch-BB.MPQ"),
        FakeMpq::bytes(&[("DBFilesClient\\Spell.dbc", &a)]),
    )
    .unwrap();
    prepare(
        &e.toml("r2.toml", &release_toml("1.0.0", "test", "", "")),
        &e.opts(true),
    )
    .unwrap();
    // own MPQ whose DBC differs → refused
    std::fs::write(
        e.root.join("overlay/Data/patch-BB.MPQ"),
        FakeMpq::bytes(&[("DBFilesClient\\Spell.dbc", &"1".repeat(64))]),
    )
    .unwrap();
    let (_, msg) = err_text(prepare(
        &e.toml("r3.toml", &release_toml("1.0.0", "test", "", "")),
        &e.opts(true),
    ));
    assert!(msg.contains("must match"), "{msg}");
    // no lister configured → refused with a clear message
    let mut o = e.opts(true);
    o.mpq = None;
    let (_, msg) = err_text(prepare(
        &e.toml("r4.toml", &release_toml("1.0.0", "test", "", "")),
        &o,
    ));
    assert!(msg.contains("--mpqcli"), "{msg}");
}

#[test]
fn dbc_set_is_order_independent_and_content_bound() {
    let e = env();
    let (h1, _) = bb_publish::build::dbc_set(&e.root.join("dbc")).unwrap();
    write_tree(
        &e.root.join("dbc2"),
        &[("item.DBC", DBC_B.to_vec()), ("SPELL.dbc", DBC_A.to_vec())],
    );
    let (h2, _) = bb_publish::build::dbc_set(&e.root.join("dbc2")).unwrap();
    assert_eq!(h1, h2);
    std::fs::write(e.root.join("dbc2/item.DBC"), b"changed").unwrap();
    assert_ne!(
        bb_publish::build::dbc_set(&e.root.join("dbc2")).unwrap().0,
        h1
    );
}

#[test]
fn promote_and_rollback_t_roll() {
    let e = env();
    e.build(&e.toml("r1.toml", &release_toml("1.0.0", "test", "", "")))
        .unwrap();
    std::fs::write(e.root.join("overlay/BBReadme.txt"), b"v2").unwrap();
    e.build(&e.toml("r2.toml", &release_toml("1.1.0", "test", "", "")))
        .unwrap();
    let fd = e.fd();
    let keys = e.keys();
    let now = time::OffsetDateTime::now_utc();

    // promote 1.0.0 then 1.1.0 to stable
    let s1 = ops::promote(&fd, "test", "stable", "1.0.0", &e.signer, None).unwrap();
    assert_eq!((s1.channel.as_str(), s1.sequence), ("stable", 1));
    let mut trust = TrustStore::default();
    let read = |ch: &str| {
        (
            std::fs::read(e.feed.join(format!("channels/{ch}.json"))).unwrap(),
            std::fs::read(e.feed.join(format!("channels/{ch}.json.sig"))).unwrap(),
        )
    };
    let (b1, g1) = read("stable");
    accept(&b1, &g1, &keys, Request::Channel("stable"), &mut trust, now).unwrap();
    let s2 = ops::promote(&fd, "test", "stable", "1.1.0", &e.signer, None).unwrap();
    assert_eq!(s2.sequence, 2);
    assert_eq!(s2.previous_version.as_deref(), Some("1.0.0"));
    let (b2, g2) = read("stable");
    accept(&b2, &g2, &keys, Request::Channel("stable"), &mut trust, now).unwrap();
    // a stable launcher refuses the test manifest
    let (bt, gt) = read("test");
    assert_eq!(
        accept(&bt, &gt, &keys, Request::Channel("stable"), &mut trust, now)
            .unwrap_err()
            .code(),
        "wrong_channel"
    );
    // promote of a version never on test is refused
    assert!(ops::promote(&fd, "test", "stable", "9.9.9", &e.signer, None).is_err());

    // rollback stable to 1.0.0 → new sequence 3, rollbackOf, same files as 1.0.0
    let rb = ops::rollback(&fd, "stable", "1.0.0", &e.signer, None).unwrap();
    assert_eq!(rb.sequence, 3);
    assert_eq!(rb.rollback_of.as_deref(), Some("1.0.0"));
    assert_eq!(rb.previous_version.as_deref(), Some("1.1.0"));
    assert_eq!(rb.files, fd.release("1.0.0").unwrap().unwrap().files);
    let (b3, g3) = read("stable");
    let got = accept(&b3, &g3, &keys, Request::Channel("stable"), &mut trust, now).unwrap();
    assert_eq!(got.version, "1.0.0");
    assert_eq!(trust.highest_sequence["stable"], 3);
    // replaying the older stable pointer (sequence 2) is refused
    let e2 = accept(&b2, &g2, &keys, Request::Channel("stable"), &mut trust, now).unwrap_err();
    assert_eq!(e2.code(), "rollback_refused");

    let l = ops::list(&fd).unwrap();
    assert_eq!(l.iter().filter(|x| x.channel == "stable").count(), 3);
    assert!(
        l.iter().any(|x| x.channel == "stable"
            && x.current
            && x.rollback_of.as_deref() == Some("1.0.0"))
    );
    ops::verify(&fd, &keys, true).unwrap().result().unwrap();
}

#[test]
fn verify_detects_missing_object_and_tampering() {
    let e = env();
    let p = e
        .build(&e.toml("r1.toml", &release_toml("1.0.0", "test", "", "")))
        .unwrap();
    let fd = e.fd();
    let f = &p.manifest.files[2];
    std::fs::write(fd.object(&f.sha256), b"corrupt same size?").unwrap();
    let r = ops::verify(&fd, &e.keys(), false).unwrap();
    assert_eq!(r.result().unwrap_err().exit_code(), 4);
    std::fs::remove_file(fd.object(&f.sha256)).unwrap();
    let r = ops::verify(&fd, &e.keys(), false).unwrap();
    assert!(r.problems.iter().any(|p| p.contains("missing")));
    // tampered manifest → signature failure (exit 3)
    let rel = e.feed.join("releases/1.0.0/manifest.json");
    let mut b = std::fs::read(&rel).unwrap();
    b[30] ^= 1;
    std::fs::write(&rel, b).unwrap();
    let r = ops::verify(&fd, &e.keys(), false).unwrap();
    assert_eq!(r.result().unwrap_err().exit_code(), 3);
    // channel publishing refuses a manifest whose objects are missing
    let mut m = p.manifest.clone();
    m.sequence = 99;
    assert_eq!(
        fd.publish_channel(&m, &e.signer).unwrap_err().exit_code(),
        4
    );
}

#[test]
fn deep_verify_detects_same_size_corruption() {
    let e = env();
    let p = e
        .build(&e.toml("r1.toml", &release_toml("1.0.0", "test", "", "")))
        .unwrap();
    let fd = e.fd();
    let f = &p.manifest.files[0];
    let mut b = std::fs::read(fd.object(&f.sha256)).unwrap();
    b[0] ^= 1;
    std::fs::write(fd.object(&f.sha256), b).unwrap();
    ops::verify(&fd, &e.keys(), false)
        .unwrap()
        .result()
        .unwrap();
    assert!(ops::verify(&fd, &e.keys(), true).unwrap().result().is_err());
}

#[test]
fn gc_keeps_referenced_objects_only() {
    let e = env();
    e.build(&e.toml("r1.toml", &release_toml("1.0.0", "test", "", "")))
        .unwrap();
    let old_bb = sha256_hex(&std::fs::read(e.root.join("overlay/Data/patch-BB.MPQ")).unwrap());
    std::fs::write(
        e.root.join("overlay/Data/patch-BB.MPQ"),
        FakeMpq::bytes(&[("Interface\\x", "02")]),
    )
    .unwrap();
    e.build(&e.toml("r2.toml", &release_toml("1.1.0", "test", "", "")))
        .unwrap();
    std::fs::write(
        e.root.join("overlay/Data/patch-BB.MPQ"),
        FakeMpq::bytes(&[("Interface\\x", "03")]),
    )
    .unwrap();
    // createdAt is fixed in tests; ordering falls back to the version
    e.build(&e.toml("r3.toml", &release_toml("1.2.0", "test", "", "")))
        .unwrap();
    let fd = e.fd();
    let dry = ops::gc(&fd, 2, true).unwrap();
    assert_eq!(dry.removed_releases, vec!["1.0.0"]);
    assert_eq!(dry.removed_objects, 1);
    assert!(
        fd.has_object(
            &old_bb,
            std::fs::metadata(fd.object(&old_bb)).unwrap().len()
        ),
        "dry run removes nothing"
    );
    let r = ops::gc(&fd, 2, false).unwrap();
    assert_eq!(r.removed_objects, 1);
    assert!(!fd.object(&old_bb).exists());
    assert!(!e.feed.join("releases/1.0.0").exists());
    ops::verify(&fd, &e.keys(), true).unwrap().result().unwrap();
    // the channel's current release is always kept, even with keep 0
    let r = ops::gc(&fd, 0, false).unwrap();
    assert!(r.kept_releases.contains(&"1.2.0".to_string()));
    ops::verify(&fd, &e.keys(), true).unwrap().result().unwrap();
}

#[test]
fn sign_file_and_keygen() {
    let e = env();
    let realm = e.root.join("realm.json");
    std::fs::write(&realm, br#"{"schema":1,"realmName":"Bronzebeard - Warcraft Reborn","endpoints":[],"authPort":3724}"#).unwrap();
    let sig = ops::sign_file(&realm, &e.signer).unwrap();
    e.keys()
        .verify(
            &std::fs::read(&realm).unwrap(),
            &std::fs::read(sig).unwrap(),
        )
        .unwrap();
    std::fs::write(e.root.join("bad.json"), b"not json").unwrap();
    assert!(ops::sign_file(&e.root.join("bad.json"), &e.signer).is_err());

    let out = e.root.join("secrets");
    let (path, entry) = ops::keygen(
        "bb-feed-2026a",
        &out,
        ops::Protection::Passphrase {
            pass: b"long test passphrase",
            log_n: 10,
        },
    )
    .unwrap();
    let s = Signer::from_key_file(&path, Some(b"long test passphrase")).unwrap();
    assert_eq!(
        bb_sign::public_key_b64(&s.key.verifying_key()),
        entry.public_key
    );
    let pubf = e.root.join("feed-keys.pub.json");
    ops::merge_pub_key(&pubf, entry.clone()).unwrap();
    ops::merge_pub_key(&pubf, entry).unwrap();
    let t = bb_sign::TrustedKeys::from_pub_json(&std::fs::read(&pubf).unwrap()).unwrap();
    assert_eq!(t.len(), 1);
    // keys inside a git work tree are refused
    std::fs::create_dir_all(e.root.join("repo/.git")).unwrap();
    let r = ops::keygen(
        "bb-feed-x",
        &e.root.join("repo/keys"),
        ops::Protection::Passphrase {
            pass: b"long test passphrase",
            log_n: 10,
        },
    );
    assert_eq!(r.unwrap_err().exit_code(), 3);
}

#[test]
fn cli_end_to_end_smoke() {
    let e = env();
    let exe = env!("CARGO_BIN_EXE_bb-publish");
    let run = |args: &[&str]| {
        std::process::Command::new(exe)
            .args(args)
            .env("BB_KEY_PASSPHRASE", "cli test passphrase")
            .output()
            .unwrap()
    };
    let secrets = e.root.join("secrets");
    let pubf = e.root.join("feed-keys.pub.json");
    let o = run(&[
        "keygen",
        "--key-id",
        "bb-feed-cli",
        "--out",
        secrets.to_str().unwrap(),
        "--protection",
        "passphrase",
        "--pub-file",
        pubf.to_str().unwrap(),
    ]);
    assert!(o.status.success(), "{}", String::from_utf8_lossy(&o.stderr));
    let key = secrets.join("bb-feed-cli.key.json");
    // own-only release so no mpqcli is needed
    write_tree(
        &e.root.join("ownbase"),
        &[("Extensions.dll", b"ours".to_vec())],
    );
    std::fs::remove_file(e.root.join("overlay/Data/patch-BB.MPQ")).unwrap();
    let t = e.toml(
        "own.toml",
        "schema = 1\nversion = \"0.1.0\"\nchannel = \"test\"\n[[layer]]\nsource = \"overlay\"\norigin = \"own\"\n[[layer]]\nsource = \"ownbase\"\norigin = \"own\"\n",
    );
    let feed = e.feed.to_str().unwrap();
    let o = run(&[
        "build",
        t.to_str().unwrap(),
        "--feed",
        feed,
        "--dry-run",
        "--public",
    ]);
    assert!(o.status.success(), "{}", String::from_utf8_lossy(&o.stderr));
    assert!(String::from_utf8_lossy(&o.stdout).contains("would upload 2 objects"));
    let o = run(&["build", t.to_str().unwrap(), "--feed", feed]);
    assert_eq!(o.status.code(), Some(3), "no key → signing error");
    let o = run(&[
        "build",
        t.to_str().unwrap(),
        "--feed",
        feed,
        "--public",
        "--key",
        key.to_str().unwrap(),
    ]);
    assert!(o.status.success(), "{}", String::from_utf8_lossy(&o.stderr));
    let o = run(&[
        "verify",
        "--feed",
        feed,
        "--keys",
        pubf.to_str().unwrap(),
        "--deep",
    ]);
    assert!(o.status.success(), "{}", String::from_utf8_lossy(&o.stdout));
    assert!(String::from_utf8_lossy(&o.stdout).contains("VERIFY FEED: OK"));
    let o = run(&["list", "--feed", feed]);
    assert!(String::from_utf8_lossy(&o.stdout).contains("0.1.0"));
    let o = run(&[
        "promote",
        "--feed",
        feed,
        "--version",
        "0.1.0",
        "--key",
        key.to_str().unwrap(),
    ]);
    assert!(o.status.success(), "{}", String::from_utf8_lossy(&o.stderr));
    let o = run(&[
        "diff",
        "0.1.0",
        "--feed",
        feed,
        "--channel",
        "stable",
        "--json",
    ]);
    assert!(o.status.success());
    let o = run(&[
        "rollback",
        "--feed",
        feed,
        "--channel",
        "stable",
        "--to",
        "0.1.0",
        "--key",
        key.to_str().unwrap(),
    ]);
    assert!(o.status.success(), "{}", String::from_utf8_lossy(&o.stderr));
    let o = run(&["gc", "--feed", feed, "--keep", "1", "--dry-run"]);
    assert!(o.status.success());
    // validation error exit code
    let bad = e.toml(
        "bad.toml",
        "schema = 1\nversion = \"x\"\nchannel = \"test\"\n",
    );
    let o = run(&["build", bad.to_str().unwrap(), "--feed", feed, "--dry-run"]);
    assert_eq!(o.status.code(), Some(1));
}

#[test]
fn sync_copies_in_order_skips_hidden_and_existing_objects() {
    let e = env();
    let t = e.toml("r1.toml", &release_toml("1.0.0", "test", "", ""));
    e.build(&t).unwrap();
    let fd = e.fd();
    assert!(e.feed.join(".publish-cache.json").exists());
    let to = e.root.join("mirror");
    let target = bb_publish::sync::SyncTarget::Dir(to.clone());

    let dry = bb_publish::sync::sync(&fd, &target, true).unwrap();
    assert!(!to.exists(), "dry run writes nothing");
    let r = bb_publish::sync::sync(&fd, &target, false).unwrap();
    assert_eq!(dry.sections, r.sections);
    let names: Vec<&str> = r.sections.iter().map(|s| s.0.as_str()).collect();
    assert_eq!(names, bb_publish::sync::ORDER.to_vec());
    assert_eq!(names.last(), Some(&"channels"));
    let objs = r.sections.iter().find(|s| s.0 == "objects").unwrap();
    assert!(objs.1 > 0);
    // the mirror is a complete, valid feed; the hash cache (local paths) is not sent
    assert!(!to.join(".publish-cache.json").exists());
    ops::verify(&FeedDir::new(&to), &e.keys(), true)
        .unwrap()
        .result()
        .unwrap();

    // second run: nothing new
    let again = bb_publish::sync::sync(&fd, &target, false).unwrap();
    assert!(
        again.sections.iter().all(|s| s.1 == 0),
        "{:?}",
        again.sections
    );
    assert_eq!(again.skipped_existing_objects, objs.1);

    // a new release sends only its new objects, then the pointer
    let t2 = e.toml(
        "r2.toml",
        &release_toml("1.0.1", "test", "", "")
            .replace("source = \"overlay\"", "source = \"overlay2\""),
    );
    write_tree(
        &e.root.join("overlay2"),
        &[("Ascension.exe", det_bytes(11, 4100))],
    );
    e.build(&t2).unwrap();
    let r3 = bb_publish::sync::sync(&fd, &target, false).unwrap();
    let o3 = r3.sections.iter().find(|s| s.0 == "objects").unwrap();
    assert_eq!(o3.1, 1, "{:?}", r3.sections);
    let ch = r3.sections.iter().find(|s| s.0 == "channels").unwrap();
    assert_eq!(ch.1, 2, "pointer + sig");
    assert_eq!(
        FeedDir::new(&to).channel("test").unwrap().unwrap().version,
        "1.0.1"
    );

    // overlapping target refused
    assert!(
        bb_publish::sync::sync(
            &fd,
            &bb_publish::sync::SyncTarget::Dir(e.feed.join("x")),
            false
        )
        .is_err()
    );
}

#[test]
fn key_export_round_trips_with_passphrase() {
    let e = env();
    let out = e.root.join("backup.key.json");
    ops::key_export(&e.signer, &out, b"correct horse battery").unwrap();
    let s = Signer::from_key_file(&out, Some(b"correct horse battery")).unwrap();
    assert_eq!(s.key.verifying_key(), e.signer.key.verifying_key());
    assert!(Signer::from_key_file(&out, Some(b"wrong passphrase!!")).is_err());
    assert!(ops::key_export(&e.signer, &out, b"correct horse battery").is_err());
}

/// Audit L6: `sync` carries the launcher-art sub-feed (D-036) along, complete and before the game feed.
#[test]
fn sync_carries_the_launcher_art_sub_feed() {
    let e = env();
    let t = e.toml("r1.toml", &release_toml("1.0.0", "test", "", ""));
    e.build(&t).unwrap();
    let art_feed = e.feed.join("launcher-art");
    write_tree(
        &e.root.join("art"),
        &[
            ("hero-a.webm", det_bytes(40, 5000)),
            ("hero-a-poster.png", det_bytes(41, 900)),
        ],
    );
    let art = e.toml(
        "art.toml",
        "schema = 1\nproduct = \"bronzebeard-launcher-art\"\nversion = \"1.0.0\"\nchannel = \"stable\"\n\
         minimumLauncherVersion = \"0.3.5\"\n\n[[layer]]\nsource = \"art\"\norigin = \"client\"\n",
    );
    let mut o = e.opts(false);
    o.feed = &art_feed;
    build(&art, &o).unwrap();
    let fd = e.fd();
    let subs: Vec<_> = bb_publish::sync::sub_feeds(&fd)
        .into_iter()
        .map(|s| s.0)
        .collect();
    assert_eq!(subs, ["launcher-art"]);

    let to = e.root.join("mirror");
    let target = bb_publish::sync::SyncTarget::Dir(to.clone());
    let r = bb_publish::sync::sync(&fd, &target, false).unwrap();
    let names: Vec<&str> = r.sections.iter().map(|s| s.0.as_str()).collect();
    let mut want: Vec<String> = bb_publish::sync::ORDER
        .iter()
        .map(|s| format!("launcher-art/{s}"))
        .collect();
    want.extend(bb_publish::sync::ORDER.iter().map(|s| s.to_string()));
    assert_eq!(names, want, "sub-feed first, each feed's channels last");
    let art_objs = r
        .sections
        .iter()
        .find(|s| s.0 == "launcher-art/objects")
        .unwrap();
    assert_eq!(art_objs.1, 2, "{:?}", r.sections);
    // both mirrors are complete, valid feeds
    ops::verify(&FeedDir::new(&to), &e.keys(), true)
        .unwrap()
        .result()
        .unwrap();
    ops::verify(&FeedDir::new(&to.join("launcher-art")), &e.keys(), true)
        .unwrap()
        .result()
        .unwrap();
    assert_eq!(
        FeedDir::new(&to.join("launcher-art"))
            .channel("stable")
            .unwrap()
            .unwrap()
            .version,
        "1.0.0"
    );
    assert!(!to.join("launcher-art").join(".publish-cache.json").exists());
    // idempotent
    let again = bb_publish::sync::sync(&fd, &target, false).unwrap();
    assert!(
        again.sections.iter().all(|s| s.1 == 0),
        "{:?}",
        again.sections
    );
    // rsync targets get the same layout
    assert_eq!(
        bb_publish::sync::SyncTarget::parse("bb@prod:/srv/feed").join("launcher-art"),
        bb_publish::sync::SyncTarget::Rsync("bb@prod:/srv/feed/launcher-art".into())
    );
}

/// Audit L2: the restore drill signs a probe file with the restored key and checks it with `verify-file`.
#[test]
fn verify_file_checks_a_detached_signature() {
    let e = env();
    let f = e.root.join("probe.json");
    std::fs::write(&f, br#"{"drill":"2026-11-14"}"#).unwrap();
    // sign with a key restored from a passphrase backup
    let out = e.root.join("backup.key.json");
    ops::key_export(&e.signer, &out, b"correct horse battery").unwrap();
    let restored = Signer::from_key_file(&out, Some(b"correct horse battery")).unwrap();
    ops::sign_file(&f, &restored).unwrap();
    assert_eq!(ops::verify_file(&f, &e.keys()).unwrap(), e.signer.key_id);
    // other keys / tampered data / no signature are refused
    assert!(ops::verify_file(&f, &bb_sign::TrustedKeys::new()).is_err());
    std::fs::write(&f, br#"{"drill":"tampered"}"#).unwrap();
    assert!(ops::verify_file(&f, &e.keys()).is_err());
    std::fs::remove_file(e.root.join("probe.json.sig")).unwrap();
    assert!(ops::verify_file(&f, &e.keys()).is_err());
}

// ------------------------------------------------------------------ T-SCHED: pre-download (§3.13)

impl Env {
    fn schedule(
        &self,
        toml: &Path,
        go_live: &str,
    ) -> Result<bb_publish::build::Prepared, PublishError> {
        let mut o = self.opts(false);
        o.go_live = Some(go_live.into());
        build(toml, &o)
    }
    /// A release that differs from 1.0.0 (its own Ascension.exe).
    fn next(&self, version: &str, seed: u64) -> PathBuf {
        write_tree(
            &self.root.join(format!("overlay-{version}")),
            &[("Ascension.exe", det_bytes(seed, 4100))],
        );
        self.toml(
            &format!("r-{version}.toml"),
            &release_toml(version, "test", "", "").replace(
                "source = \"overlay\"",
                &format!("source = \"overlay-{version}\""),
            ),
        )
    }
    fn read(&self, rel: &str) -> Vec<u8> {
        std::fs::read(self.feed.join(rel)).unwrap()
    }
    fn first(&self) {
        self.build(&self.toml("r1.toml", &release_toml("1.0.0", "test", "", "")))
            .unwrap();
    }
}

#[test]
fn scheduled_build_writes_only_the_scheduled_pointer() {
    let e = env();
    e.first();
    let ch_before = e.read("channels/test.json");
    // ISO 8601 with an offset is normalised to UTC
    let p = e
        .schedule(&e.next("1.1.0", 21), "2026-11-20T19:00:00+01:00")
        .unwrap();
    let m = &p.manifest;
    assert_eq!(m.go_live.as_deref(), Some("2026-11-20T18:00:00Z"));
    assert_eq!(p.report.go_live.as_deref(), Some("2026-11-20T18:00:00Z"));
    assert_eq!(
        (m.sequence, m.previous_version.as_deref()),
        (2, Some("1.0.0"))
    );
    let fd = e.fd();
    for f in &m.files {
        assert!(
            fd.has_object(&f.sha256, f.size),
            "objects are uploaded at schedule time"
        );
    }
    assert!(e.feed.join("channels/test.scheduled.json.sig").exists());
    assert!(
        !e.feed.join("releases/1.1.0").exists(),
        "no release folder before go-live"
    );
    assert!(!e.feed.join("history/test/00000002.json").exists());
    assert_eq!(
        e.read("channels/test.json"),
        ch_before,
        "channel pointer untouched"
    );
    assert_eq!(
        fd.channels().unwrap(),
        vec!["test".to_string()],
        "a scheduled pointer is not a channel"
    );

    // what an old launcher accepts: still 1.0.0
    let old = accept(
        &e.read("channels/test.json"),
        &e.read("channels/test.json.sig"),
        &e.keys(),
        Request::Channel("test"),
        &mut TrustStore::default(),
        time::OffsetDateTime::now_utc(),
    )
    .unwrap();
    assert_eq!(old.version, "1.0.0");
    // what a new launcher accepts from the scheduled pointer
    let s = bb_update::predownload::accept_scheduled(
        &e.read("channels/test.scheduled.json"),
        &e.read("channels/test.scheduled.json.sig"),
        &e.keys(),
        &old,
        &mut TrustStore::default(),
        time::OffsetDateTime::now_utc(),
    )
    .unwrap()
    .unwrap();
    assert_eq!(&s, m);

    // verify covers it; list shows it
    let r = ops::verify(&fd, &e.keys(), true).unwrap();
    r.result().unwrap();
    assert_eq!(r.manifests, 4, "release + channel + history + scheduled");
    let l = ops::list(&fd).unwrap();
    let sl = l.iter().find(|x| x.version == "1.1.0").unwrap();
    assert_eq!(
        sl.scheduled_go_live.as_deref(),
        Some("2026-11-20T18:00:00Z")
    );
    assert!(!sl.current);

    // gc keeps the scheduled objects
    let g = ops::gc(&fd, 1, false).unwrap();
    assert_eq!(g.removed_objects, 0, "{g:?}");

    // refusals: a second schedule on the channel, a past time, a bad time, the same version again
    let (c, t) = err_text(e.schedule(&e.next("1.2.0", 22), "2026-12-01T00:00:00Z"));
    assert!(
        c == 1 && t.contains("already has release 1.1.0 scheduled"),
        "{t}"
    );
    ops::unschedule(&fd, "test").unwrap();
    let (c, t) = err_text(e.schedule(&e.next("1.2.0", 22), "2026-11-01T00:00:00Z"));
    assert!(c == 1 && t.contains("not in the future"), "{t}");
    let (c, t) = err_text(e.schedule(&e.next("1.2.0", 22), "next friday"));
    assert!(c == 1 && t.contains("ISO 8601"), "{t}");
    e.schedule(&e.next("1.2.0", 22), "2026-12-01T00:00:00Z")
        .unwrap();
    let (c, t) = err_text(e.build(&e.next("1.2.0", 22)));
    assert!(c == 1 && t.contains("already scheduled"), "{t}");
}

#[test]
fn go_live_copies_the_signed_bytes_and_removes_the_pointer() {
    let e = env();
    e.first();
    e.schedule(&e.next("1.1.0", 21), "2026-11-20T18:00:00Z")
        .unwrap();
    let fd = e.fd();
    let sb = e.read("channels/test.scheduled.json");
    let ss = e.read("channels/test.scheduled.json.sig");
    // before goLive: nothing changes
    let r = ops::go_live(&fd, "test", None, Some("2026-11-20T17:59:59Z".into())).unwrap();
    assert_eq!(
        r,
        ops::GoLive::NotYet {
            version: "1.1.0".into(),
            go_live: "2026-11-20T18:00:00Z".into()
        }
    );
    assert!(e.feed.join("channels/test.scheduled.json").exists());
    // at goLive, without any key: exact bytes and signature move to release, history and channel
    let r = ops::go_live(&fd, "test", None, Some("2026-11-20T18:00:00Z".into())).unwrap();
    assert_eq!(
        r,
        ops::GoLive::Published {
            version: "1.1.0".into(),
            sequence: 2,
            resigned: false
        }
    );
    for rel in [
        "channels/test.json",
        "history/test/00000002.json",
        "releases/1.1.0/manifest.json",
    ] {
        assert_eq!(e.read(rel), sb, "{rel}");
        assert_eq!(e.read(&format!("{rel}.sig")), ss, "{rel}.sig");
    }
    assert!(!e.feed.join("channels/test.scheduled.json").exists());
    assert!(!e.feed.join("channels/test.scheduled.json.sig").exists());
    ops::verify(&fd, &e.keys(), true).unwrap().result().unwrap();
    // an old launcher now gets 1.1.0 (goLive is an unknown field to it, and in the past)
    let m = accept(
        &e.read("channels/test.json"),
        &e.read("channels/test.json.sig"),
        &e.keys(),
        Request::Channel("test"),
        &mut TrustStore::default(),
        time::OffsetDateTime::now_utc(),
    )
    .unwrap();
    assert_eq!((m.version.as_str(), m.sequence), ("1.1.0", 2));
    // idempotent
    assert_eq!(
        ops::go_live(&fd, "test", None, None).unwrap(),
        ops::GoLive::NothingScheduled
    );
    // the next build continues the sequence
    assert_eq!(e.build(&e.next("1.2.0", 23)).unwrap().manifest.sequence, 3);
}

#[test]
fn hotfix_before_go_live_then_go_live_resigns() {
    let e = env();
    e.first();
    e.schedule(&e.next("1.1.0", 21), "2026-11-20T18:00:00Z")
        .unwrap();
    // hotfix 1.0.1 on the live channel: sequence 3, above the scheduled 2
    let hf = e.build(&e.next("1.0.1", 24)).unwrap();
    assert_eq!(hf.manifest.sequence, 3);
    let fd = e.fd();
    ops::verify(&fd, &e.keys(), false)
        .unwrap()
        .result()
        .unwrap();
    // copying would lower the channel's sequence: refused without a key …
    let err = ops::go_live(&fd, "test", None, Some("2026-11-21T00:00:00Z".into())).unwrap_err();
    assert_eq!(err.exit_code(), 3, "{err}");
    assert!(e.feed.join("channels/test.scheduled.json").exists());
    // … re-signed as the next sequence with one
    let r = ops::go_live(
        &fd,
        "test",
        Some(&e.signer),
        Some("2026-11-21T00:00:00Z".into()),
    )
    .unwrap();
    assert_eq!(
        r,
        ops::GoLive::Published {
            version: "1.1.0".into(),
            sequence: 4,
            resigned: true
        }
    );
    let c = fd.channel("test").unwrap().unwrap();
    assert_eq!(
        (c.version.as_str(), c.previous_version.as_deref()),
        ("1.1.0", Some("1.0.1"))
    );
    ops::verify(&fd, &e.keys(), true).unwrap().result().unwrap();
}

#[test]
fn unschedule_never_reuses_the_sequence_and_superseded_is_reported() {
    let e = env();
    e.first();
    e.schedule(&e.next("1.1.0", 21), "2026-11-20T18:00:00Z")
        .unwrap();
    let fd = e.fd();
    let m = ops::unschedule(&fd, "test").unwrap().unwrap();
    assert_eq!(m.version, "1.1.0");
    assert!(!e.feed.join("channels/test.scheduled.json").exists());
    assert!(
        e.feed
            .join("channels/.cancelled/test-00000002.json.sig")
            .exists()
    );
    assert!(ops::unschedule(&fd, "test").unwrap().is_none());
    ops::verify(&fd, &e.keys(), false)
        .unwrap()
        .result()
        .unwrap();
    // a cancelled sequence is never handed out again
    let p = e
        .schedule(&e.next("1.1.1", 25), "2026-11-20T18:00:00Z")
        .unwrap();
    assert_eq!(p.manifest.sequence, 3);

    // a regular release above the scheduled version makes it stale: verify says so, go-live cancels it
    e.build(&e.next("1.2.0", 26)).unwrap();
    let r = ops::verify(&fd, &e.keys(), false).unwrap();
    assert!(
        r.problems.iter().any(|p| p.contains("not newer")),
        "{:?}",
        r.problems
    );
    let g = ops::go_live(&fd, "test", None, Some("2026-11-21T00:00:00Z".into())).unwrap();
    assert_eq!(
        g,
        ops::GoLive::Superseded {
            version: "1.1.1".into(),
            channel_version: "1.2.0".into()
        }
    );
    ops::verify(&fd, &e.keys(), false)
        .unwrap()
        .result()
        .unwrap();
}

#[test]
fn verify_rejects_a_tampered_or_incomplete_scheduled_pointer() {
    let e = env();
    e.first();
    let p = e
        .schedule(&e.next("1.1.0", 21), "2026-11-20T18:00:00Z")
        .unwrap();
    let fd = e.fd();
    // missing object
    let exe = p
        .manifest
        .files
        .iter()
        .find(|f| f.path == "Ascension.exe")
        .unwrap();
    let obj = fd.object(&exe.sha256);
    let keep = std::fs::read(&obj).unwrap();
    std::fs::remove_file(&obj).unwrap();
    let r = ops::verify(&fd, &e.keys(), false).unwrap();
    assert!(
        r.problems
            .iter()
            .any(|x| x.contains("scheduled") && x.contains("missing")),
        "{:?}",
        r.problems
    );
    std::fs::write(&obj, keep).unwrap();
    // tampered pointer
    let rel = e.feed.join("channels/test.scheduled.json");
    let mut b = std::fs::read(&rel).unwrap();
    let i = b.windows(7).position(|w| w == b"Release").unwrap();
    b[i] = b'r';
    std::fs::write(&rel, b).unwrap();
    let r = ops::verify(&fd, &e.keys(), false).unwrap();
    assert!(!r.bad_signatures.is_empty(), "{r:?}");
}

#[test]
fn sync_removes_a_scheduled_pointer_the_source_no_longer_has() {
    let e = env();
    e.first();
    e.schedule(&e.next("1.1.0", 21), "2026-11-20T18:00:00Z")
        .unwrap();
    let fd = e.fd();
    let to = e.root.join("mirror");
    let target = bb_publish::sync::SyncTarget::Dir(to.clone());
    bb_publish::sync::sync(&fd, &target, false).unwrap();
    assert!(to.join("channels/test.scheduled.json").exists());
    ops::verify(&FeedDir::new(&to), &e.keys(), true)
        .unwrap()
        .result()
        .unwrap();
    // cancelled at the source → gone on the target after the next sync (it cannot go live there)
    ops::unschedule(&fd, "test").unwrap();
    assert!(!to.join("channels/.cancelled").exists());
    let dry = bb_publish::sync::sync(&fd, &target, true).unwrap();
    assert!(
        to.join("channels/test.scheduled.json").exists(),
        "dry run deletes nothing"
    );
    let r = bb_publish::sync::sync(&fd, &target, false).unwrap();
    assert_eq!(dry.sections, r.sections);
    assert!(!to.join("channels/test.scheduled.json").exists());
    assert!(!to.join("channels/test.scheduled.json.sig").exists());
    assert!(
        !to.join("channels/.cancelled").exists(),
        "audit stays local"
    );
    assert!(
        to.join("channels/test.json").exists(),
        "the channel pointer stays"
    );
    ops::verify(&FeedDir::new(&to), &e.keys(), true)
        .unwrap()
        .result()
        .unwrap();
}

#[test]
fn cli_schedule_go_live_unschedule() {
    let e = env();
    let exe = env!("CARGO_BIN_EXE_bb-publish");
    let run = |args: &[&str]| {
        std::process::Command::new(exe)
            .args(args)
            .env("BB_KEY_PASSPHRASE", "cli test passphrase")
            .output()
            .unwrap()
    };
    let out = |o: &std::process::Output| String::from_utf8_lossy(&o.stdout).to_string();
    let secrets = e.root.join("secrets");
    let pubf = e.root.join("feed-keys.pub.json");
    let o = run(&[
        "keygen",
        "--key-id",
        "bb-feed-cli",
        "--out",
        secrets.to_str().unwrap(),
        "--protection",
        "passphrase",
        "--pub-file",
        pubf.to_str().unwrap(),
    ]);
    assert!(o.status.success(), "{}", String::from_utf8_lossy(&o.stderr));
    let key = secrets.join("bb-feed-cli.key.json");
    write_tree(
        &e.root.join("ownbase"),
        &[("Extensions.dll", b"ours".to_vec())],
    );
    std::fs::remove_file(e.root.join("overlay/Data/patch-BB.MPQ")).unwrap();
    let own = |v: &str| {
        e.toml(
            &format!("own-{v}.toml"),
            &format!(
                "schema = 1\nversion = \"{v}\"\nchannel = \"test\"\n[[layer]]\nsource = \"overlay\"\norigin = \"own\"\n[[layer]]\nsource = \"ownbase\"\norigin = \"own\"\n"
            ),
        )
    };
    let feed = e.feed.to_str().unwrap();
    let k = key.to_str().unwrap();
    let t1 = own("0.1.0");
    let o = run(&["build", t1.to_str().unwrap(), "--feed", feed, "--key", k]);
    assert!(o.status.success(), "{}", String::from_utf8_lossy(&o.stderr));
    let t2 = own("0.2.0");
    let o = run(&[
        "build",
        t2.to_str().unwrap(),
        "--feed",
        feed,
        "--key",
        k,
        "--go-live",
        "2099-01-01T00:00:00+01:00",
    ]);
    assert!(o.status.success(), "{}", String::from_utf8_lossy(&o.stderr));
    assert!(
        out(&o).contains("scheduled, goes live 2098-12-31T23:00:00Z"),
        "{}",
        out(&o)
    );
    let o = run(&["verify", "--feed", feed, "--keys", pubf.to_str().unwrap()]);
    assert!(o.status.success(), "{}", out(&o));
    assert!(out(&o).contains("VERIFY FEED: OK"));
    let o = run(&["list", "--feed", feed]);
    assert!(
        out(&o).contains("0.2.0") && out(&o).contains("scheduled, goes live 2098-12-31T23:00:00Z"),
        "{}",
        out(&o)
    );
    let o = run(&["go-live", "--feed", feed]);
    assert!(o.status.success(), "{}", String::from_utf8_lossy(&o.stderr));
    assert!(
        out(&o).contains("test: 0.2.0 goes live at 2098-12-31T23:00:00Z; nothing changed"),
        "{}",
        out(&o)
    );
    let o = run(&["unschedule", "--feed", feed, "--channel", "test"]);
    assert!(o.status.success(), "{}", String::from_utf8_lossy(&o.stderr));
    assert!(out(&o).contains("cancelled"), "{}", out(&o));
    let o = run(&["go-live", "--feed", feed]);
    assert!(out(&o).contains("nothing scheduled"), "{}", out(&o));
    let t3 = own("0.3.0");
    let o = run(&[
        "build",
        t3.to_str().unwrap(),
        "--feed",
        feed,
        "--key",
        k,
        "--go-live",
        "2000-01-01T00:00:00Z",
    ]);
    assert_eq!(
        o.status.code(),
        Some(1),
        "a past goLive is a validation error"
    );
}
