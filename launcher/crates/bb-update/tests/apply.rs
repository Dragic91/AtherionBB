//! T-APPLY: crash after every step of the transactional apply (§3.7) and of recovery (§3.8);
//! the tree must be exactly the old or exactly the new release (hash compare).

mod common;

use std::collections::BTreeMap;
use std::path::Path;
use std::sync::{Arc, Mutex};

use bb_manifest::{DeleteEntry, Manifest};
use bb_testkit::{FixFile, det_bytes, manifest_for, rel_path, sha256_hex, tree_dirs, tree_hashes};
use bb_update::Error;
use bb_update::apply::{self, ApplyOptions, Recovery};
use bb_update::failpoint::Failpoints;
use bb_update::state::{Meta, State};
use common::*;

struct Release {
    m: Manifest,
    files: Vec<FixFile>,
}

fn v1() -> Release {
    let mut files = base_files(100);
    files.push(FixFile::new("Data/keep.MPQ", det_bytes(101, 3000)));
    files.push(FixFile::new("Data/obsolete.MPQ", det_bytes(102, 1000)));
    files.push(FixFile::new("Data/obsolete-mod.MPQ", det_bytes(103, 1000)));
    files.push(FixFile::new(
        "Data/enUS/replace-me.MPQ",
        det_bytes(104, 2000),
    ));
    let m = manifest_for("test", "1.0.0", 1, &files);
    Release { m, files }
}

fn v2() -> Release {
    let mut files = base_files(100);
    files[0] =
        FixFile::new("Ascension.exe", det_bytes(200, 3100)).mode(bb_manifest::Mode::Required);
    files.push(FixFile::new("Data/keep.MPQ", det_bytes(101, 3000)));
    files.push(FixFile::new(
        "Data/enUS/replace-me.MPQ",
        det_bytes(204, 2100),
    ));
    files.push(FixFile::new(
        "Interface/AddOns/BBCore/BBCore.toc",
        b"## Title: BB".to_vec(),
    ));
    files.push(FixFile::new(
        "Interface/AddOns/BBCore/deep/x/core.lua",
        det_bytes(205, 500),
    ));
    let mut m = manifest_for("test", "1.1.0", 2, &files);
    m.deletes = vec![DeleteEntry {
        path: "Data/patch-RETIRED.MPQ".into(),
        sha256: vec![sha256_hex(b"retired")],
        force: false,
    }];
    Release { m, files }
}

/// A v1 profile with player data and an edited obsolete file.
fn setup_v1(root: &Path) {
    let r = v1();
    install(root, &r.m, &r.files);
    std::fs::write(rel_path(root, "Data/obsolete-mod.MPQ"), b"player edit").unwrap();
    std::fs::write(rel_path(root, "Data/patch-RETIRED.MPQ"), b"retired").unwrap();
    std::fs::create_dir_all(rel_path(root, "WTF")).unwrap();
    std::fs::write(rel_path(root, "WTF/Config.wtf"), b"SET gxWindow \"1\"\r\n").unwrap();
    // objects for v2 are already downloaded (this test is about apply, not download)
    put_objects(root, &v2().files);
}

#[derive(Debug, PartialEq, Eq, Clone)]
struct Snapshot {
    files: BTreeMap<String, String>,
    dirs: Vec<String>,
    state_version: Option<String>,
}

fn snap(root: &Path) -> Snapshot {
    Snapshot {
        files: tree_hashes(root),
        dirs: tree_dirs(root),
        state_version: State::load(&Meta::new(root)).unwrap().map(|s| s.version),
    }
}

fn opts_with(fp: Failpoints) -> ApplyOptions {
    ApplyOptions {
        failpoints: fp,
        ..opts()
    }
}

fn plan_v2(root: &Path) -> bb_update::plan::Plan {
    let r = v2();
    let st = State::load(&Meta::new(root)).unwrap();
    bb_update::plan::plan(&input(root, &r.m, "pristine"), st.as_ref()).unwrap()
}

/// Expected old and new trees, and the ordered list of apply failpoint names.
fn reference() -> (Snapshot, Snapshot, Vec<String>) {
    let d = tempfile::tempdir().unwrap();
    setup_v1(d.path());
    let old = snap(d.path());
    let names = Arc::new(Mutex::new(vec![]));
    let n2 = names.clone();
    let fp = Failpoints::new(Arc::new(move |n: &str| {
        n2.lock().unwrap().push(n.to_string());
        false
    }));
    let p = plan_v2(d.path());
    apply::apply(&Meta::new(d.path()), &p, &opts_with(fp)).unwrap();
    let new = snap(d.path());
    let names = names.lock().unwrap().clone();
    (old, new, names)
}

#[test]
fn reference_trees_are_what_we_expect() {
    let (old, new, names) = reference();
    assert_eq!(old.state_version.as_deref(), Some("1.0.0"));
    assert_eq!(new.state_version.as_deref(), Some("1.1.0"));
    assert!(
        new.files
            .contains_key("Interface/AddOns/BBCore/deep/x/core.lua")
    );
    assert!(!new.files.contains_key("Data/obsolete.MPQ"));
    assert!(!new.files.contains_key("Data/obsolete-mod.MPQ"));
    assert!(!new.files.contains_key("Data/patch-RETIRED.MPQ"));
    assert_eq!(
        new.files["WTF/Config.wtf"], old.files["WTF/Config.wtf"],
        "player data untouched"
    );
    // every step is covered: journal, 4 new dirs, backups/placements, state, commit, cleanup
    for must in [
        "staged",
        "journal-written",
        "dir-created:0",
        "dir-created:3",
        "state-new-written",
        "journal-committed",
        "state-renamed",
        "preserved",
        "cleaned",
        "journal-deleted",
    ] {
        assert!(
            names.iter().any(|n| n == must),
            "missing failpoint {must} in {names:?}"
        );
    }
    assert!(names.iter().filter(|n| n.starts_with("backed-up:")).count() >= 5);
    assert!(names.iter().filter(|n| n.starts_with("placed:")).count() >= 4);
}

#[test]
fn crash_after_every_apply_step_recovers_to_exact_old_or_new() {
    let (old, new, names) = reference();
    let commit_idx = names.iter().position(|n| n == "journal-committed").unwrap();
    for (i, name) in names.iter().enumerate() {
        let d = tempfile::tempdir().unwrap();
        setup_v1(d.path());
        assert_eq!(snap(d.path()), old);
        let p = plan_v2(d.path());
        let target = name.clone();
        let fp = Failpoints::new(Arc::new(move |n: &str| n == target));
        let e = apply::apply(&Meta::new(d.path()), &p, &opts_with(fp)).unwrap_err();
        assert!(matches!(e, Error::Failpoint(_)), "{name}: {e}");
        // "restart": recovery runs before anything else
        let rec = apply::recover(d.path(), &Failpoints::default()).unwrap();
        let after = snap(d.path());
        if i >= commit_idx {
            assert_eq!(after, new, "crash at {name} must finish the new release");
            assert!(
                matches!(rec, Recovery::Completed | Recovery::Nothing),
                "{name}: {rec:?}"
            );
        } else {
            assert_eq!(after, old, "crash at {name} must restore the old release");
            assert!(
                matches!(rec, Recovery::RolledBack | Recovery::Nothing),
                "{name}: {rec:?}"
            );
        }
        assert!(!d.path().join(".bronzebeard/transaction.json").exists());
        assert!(!d.path().join(".bronzebeard/stage").exists() || i < 1);
        // and the next update converges to the new release
        put_objects(d.path(), &v2().files);
        let p = plan_v2(d.path());
        apply::apply(&Meta::new(d.path()), &p, &opts()).unwrap();
        assert_eq!(snap(d.path()), new, "after re-run from crash at {name}");
        if i < commit_idx {
            // the preserved copy exists after the successful re-run
            let pres = d
                .path()
                .join(".bronzebeard/preserved/1.0.0/Data/obsolete-mod.MPQ");
            assert_eq!(std::fs::read(pres).unwrap(), b"player edit", "{name}");
        }
    }
}

#[test]
fn crash_during_recovery_is_idempotent() {
    let (old, new, names) = reference();
    // crash points inside the apply that leave a journal behind
    let crash_points: Vec<&String> = names
        .iter()
        .filter(|n| {
            n.starts_with("placed:")
                || n.as_str() == "journal-committed"
                || n.as_str() == "state-renamed"
        })
        .collect();
    for cp in crash_points {
        // collect recovery step names for this crash point
        let d = tempfile::tempdir().unwrap();
        setup_v1(d.path());
        let t = cp.clone();
        let p = plan_v2(d.path());
        let _ = apply::apply(
            &Meta::new(d.path()),
            &p,
            &opts_with(Failpoints::new(Arc::new(move |n: &str| n == t))),
        );
        let rnames = Arc::new(Mutex::new(vec![]));
        let r2 = rnames.clone();
        let committed = apply::read_journal(&Meta::new(d.path()))
            .unwrap()
            .unwrap()
            .phase
            == apply::Phase::Committed;
        apply::recover(
            d.path(),
            &Failpoints::new(Arc::new(move |n: &str| {
                r2.lock().unwrap().push(n.to_string());
                false
            })),
        )
        .unwrap();
        let expect = if committed { &new } else { &old };
        assert_eq!(&snap(d.path()), expect);
        for rn in rnames.lock().unwrap().iter() {
            let d = tempfile::tempdir().unwrap();
            setup_v1(d.path());
            let t = cp.clone();
            let p = plan_v2(d.path());
            let _ = apply::apply(
                &Meta::new(d.path()),
                &p,
                &opts_with(Failpoints::new(Arc::new(move |n: &str| n == t))),
            );
            let t2 = rn.clone();
            let e = apply::recover(d.path(), &Failpoints::new(Arc::new(move |n: &str| n == t2)))
                .unwrap_err();
            assert!(matches!(e, Error::Failpoint(_)));
            // second restart
            apply::recover(d.path(), &Failpoints::default()).unwrap();
            assert_eq!(
                &snap(d.path()),
                expect,
                "crash at {cp}, then in recovery at {rn}"
            );
        }
    }
}

#[cfg(windows)]
#[test]
fn locked_target_rolls_back() {
    use std::os::windows::fs::OpenOptionsExt;
    let (old, _new, _) = reference();
    let d = tempfile::tempdir().unwrap();
    setup_v1(d.path());
    let p = plan_v2(d.path());
    // the game holds Data/enUS/replace-me.MPQ open without share-delete
    let _lock = std::fs::OpenOptions::new()
        .read(true)
        .share_mode(0)
        .open(rel_path(d.path(), "Data/enUS/replace-me.MPQ"))
        .unwrap();
    let e = apply::apply(&Meta::new(d.path()), &p, &opts()).unwrap_err();
    assert_eq!(e.code(), "rolled_back", "{e}");
    drop(_lock);
    assert_eq!(snap(d.path()), old);
    assert!(!d.path().join(".bronzebeard/transaction.json").exists());
}

#[test]
fn copy_fallback_without_hard_links() {
    let (_old, new, _) = reference();
    let d = tempfile::tempdir().unwrap();
    setup_v1(d.path());
    let r = v2();
    let st = State::load(&Meta::new(d.path())).unwrap();
    let mut i = input(d.path(), &r.m, "pristine");
    i.allow_hardlinks = false;
    let p = bb_update::plan::plan(&i, st.as_ref()).unwrap();
    assert!(!p.hard_links);
    let o = ApplyOptions {
        allow_hardlinks: false,
        ..opts()
    };
    apply::apply(&Meta::new(d.path()), &p, &o).unwrap();
    assert_eq!(snap(d.path()), new);
}

#[test]
fn unreadable_journal_stops_and_keeps_everything() {
    let d = tempfile::tempdir().unwrap();
    setup_v1(d.path());
    let before = snap(d.path());
    std::fs::write(d.path().join(".bronzebeard/transaction.json"), b"{ garbage").unwrap();
    let e = apply::recover(d.path(), &Failpoints::default()).unwrap_err();
    assert_eq!(e.code(), "repair_needed");
    assert_eq!(snap(d.path()), before);
    assert!(d.path().join(".bronzebeard/transaction.json").exists());
}

#[test]
fn no_change_writes_nothing() {
    let d = tempfile::tempdir().unwrap();
    let r = v1();
    install(d.path(), &r.m, &r.files);
    let st = std::fs::read(d.path().join(".bronzebeard/state.json")).unwrap();
    let p = bb_update::plan::plan(
        &input(d.path(), &r.m, "pristine"),
        State::load(&Meta::new(d.path())).unwrap().as_ref(),
    )
    .unwrap();
    assert!(!p.needs_state_write);
    apply::apply(&Meta::new(d.path()), &p, &opts()).unwrap();
    assert_eq!(
        std::fs::read(d.path().join(".bronzebeard/state.json")).unwrap(),
        st
    );
}
