//! T-PLAN: planner rules (§3.5), table-driven on temp dirs.

mod common;

use std::collections::BTreeSet;

use bb_manifest::{Component, DeleteEntry, Mode};
use bb_testkit::{FixFile, det_bytes, manifest_for, rel_path, sha256_hex, tree_hashes};
use bb_update::Error;
use bb_update::plan::{KeepReason, Op, PlanMode, Source};
use common::*;

fn tmp() -> tempfile::TempDir {
    tempfile::tempdir().unwrap()
}

#[test]
fn fresh_install_adds_everything_and_counts_bytes() {
    let d = tmp();
    let files = base_files(1);
    let m = manifest_for("test", "1.0.0", 1, &files);
    let i = input(d.path(), &m, "pristine");
    let p = plan_of(&i);
    assert_eq!(p.add.len(), 3);
    assert!(p.replace.is_empty() && p.delete.is_empty());
    assert_eq!(p.objects.len(), 3);
    assert_eq!(p.download_bytes, 10_000);
    // largest first
    assert_eq!(p.objects[0].size, 5000);
    assert!(p.needs_update);
    assert!(p.add.iter().all(|c| c.source == Some(Source::Feed)));
}

#[test]
fn fast_path_then_slow_path() {
    let d = tmp();
    let files = base_files(2);
    let m = manifest_for("test", "1.0.0", 1, &files);
    install(d.path(), &m, &files);
    let p = plan_of(&input(d.path(), &m, "pristine"));
    assert!(!p.needs_update && !p.needs_state_write);
    assert!(p.keep.iter().all(|k| k.reason == KeepReason::UpToDate));

    // Rewrite identical bytes: fingerprint changes, content does not → slow path says up to date.
    let f = rel_path(d.path(), "Data/common.MPQ");
    std::thread::sleep(std::time::Duration::from_millis(20));
    std::fs::write(&f, &files[2].data).unwrap();
    let p = plan_of(&input(d.path(), &m, "pristine"));
    assert!(!p.needs_update);
    assert!(
        p.needs_state_write,
        "fingerprint refresh is written to state"
    );
    assert_eq!(
        keep_reason(&p, "Data/common.MPQ"),
        Some(KeepReason::UpToDate)
    );
}

#[test]
fn same_size_different_content_is_replaced() {
    let d = tmp();
    let files = base_files(3);
    let m = manifest_for("test", "1.0.0", 1, &files);
    install(d.path(), &m, &files);
    let mut bytes = files[2].data.clone();
    bytes[100] ^= 1;
    std::fs::write(rel_path(d.path(), "Data/common.MPQ"), &bytes).unwrap();
    let p = plan_of(&input(d.path(), &m, "pristine"));
    assert_eq!(paths(&p.replace), vec!["Data/common.MPQ"]);
}

#[test]
fn mpq_toggle_kept_on_update_restored_on_repair() {
    let d = tmp();
    let files = base_files(4);
    let m = manifest_for("test", "1.0.0", 1, &files);
    install(d.path(), &m, &files);
    let f = rel_path(d.path(), "Data/common.MPQ");
    std::fs::rename(&f, f.with_extension("MPQ.DISABLED")).unwrap();
    let p = plan_of(&input(d.path(), &m, "pristine"));
    assert_eq!(keep_reason(&p, "Data/common.MPQ"), Some(KeepReason::Toggle));
    assert!(!p.needs_update);

    let mut i = input(d.path(), &m, "pristine");
    i.mode = PlanMode::Repair;
    let p = plan_of(&i);
    assert_eq!(paths(&p.add), vec!["Data/common.MPQ"]);
    assert_eq!(paths(&p.delete), vec!["Data/common.MPQ.DISABLED"]);
    // the renamed file is reused, nothing to download
    assert!(matches!(p.add[0].source, Some(Source::Local(_))));
    assert_eq!(p.download_bytes, 0);
    bb_update::apply::apply(&bb_update::state::Meta::new(d.path()), &p, &opts()).unwrap();
    assert_eq!(tree_hashes(d.path()), expected_tree(&files, &[]));
}

/// Repair dialog "Restore disabled patches" off: the renamed patch stays disabled, the rest is still repaired.
#[test]
fn repair_keeps_mpq_toggle_when_asked() {
    let d = tmp();
    let files = base_files(4);
    let m = manifest_for("test", "1.0.0", 1, &files);
    install(d.path(), &m, &files);
    let f = rel_path(d.path(), "Data/common.MPQ");
    std::fs::rename(&f, f.with_extension("MPQ.DISABLED")).unwrap();
    let mut i = input(d.path(), &m, "pristine");
    i.mode = PlanMode::Repair;
    i.keep_toggles = true;
    let p = plan_of(&i);
    assert_eq!(keep_reason(&p, "Data/common.MPQ"), Some(KeepReason::Toggle));
    assert!(p.add.is_empty() && p.delete.is_empty(), "{p:?}");
}

#[test]
fn graphics_toggles_follow_settings_in_repair() {
    let d = tmp();
    let mut files = base_files(5);
    files.push(FixFile::new("d3d9.dll", det_bytes(50, 700)));
    files.push(FixFile::new("dxgi.dll", det_bytes(51, 700)));
    let m = manifest_for("test", "1.0.0", 1, &files);
    install(d.path(), &m, &files);
    for n in ["d3d9.dll", "dxgi.dll"] {
        let f = rel_path(d.path(), n);
        std::fs::rename(&f, f.with_extension("dll.DISABLED")).unwrap();
    }
    let p = plan_of(&input(d.path(), &m, "pristine"));
    assert_eq!(keep_reason(&p, "d3d9.dll"), Some(KeepReason::Toggle));
    let mut i = input(d.path(), &m, "pristine");
    i.mode = PlanMode::Repair;
    i.graphics.d3d9_off = true;
    let p = plan_of(&i);
    assert_eq!(
        keep_reason(&p, "d3d9.dll"),
        Some(KeepReason::GraphicsToggle)
    );
    assert_eq!(paths(&p.add), vec!["dxgi.dll"]);
}

#[test]
fn dxvk_d3d11_stays_disabled_in_update_and_repair() {
    let d = tmp();
    let mut files = base_files(7);
    files.push(FixFile::new("d3d11.dll", det_bytes(52, 700)));
    let m = manifest_for("test", "1.0.0", 1, &files);
    install(d.path(), &m, &files);
    let f = rel_path(d.path(), "d3d11.dll");
    std::fs::rename(&f, f.with_extension("dll.DISABLED")).unwrap();
    for mode in [PlanMode::Update, PlanMode::Repair] {
        let mut i = input(d.path(), &m, "pristine");
        i.mode = mode;
        let p = plan_of(&i);
        assert_eq!(
            keep_reason(&p, "d3d11.dll"),
            Some(KeepReason::GraphicsToggle)
        );
        assert!(p.add.is_empty() && p.delete.is_empty(), "{p:?}");
    }
}

#[test]
fn player_dll_kept_required_dll_restored() {
    let d = tmp();
    let mut files = base_files(6);
    files.push(FixFile::new("dxvk-helper.dll", det_bytes(60, 900)));
    let m = manifest_for("test", "1.0.0", 1, &files);
    install(d.path(), &m, &files);
    std::fs::write(rel_path(d.path(), "dxvk-helper.dll"), b"player build").unwrap();
    std::fs::write(rel_path(d.path(), "Extensions.dll"), b"tampered").unwrap();
    let p = plan_of(&input(d.path(), &m, "pristine"));
    assert_eq!(
        keep_reason(&p, "dxvk-helper.dll"),
        Some(KeepReason::PlayerDll)
    );
    assert_eq!(paths(&p.replace), vec!["Extensions.dll"]);
    // required: a .DISABLED toggle is not honoured either
    std::fs::remove_file(rel_path(d.path(), "Extensions.dll")).unwrap();
    std::fs::write(rel_path(d.path(), "Extensions.dll.DISABLED"), b"x").unwrap();
    let p = plan_of(&input(d.path(), &m, "pristine"));
    assert_eq!(paths(&p.add), vec!["Extensions.dll"]);
    // repair restores the player DLL too
    let mut i = input(d.path(), &m, "pristine");
    i.mode = PlanMode::Repair;
    let p = plan_of(&i);
    assert_eq!(paths(&p.replace), vec!["dxvk-helper.dll"]);
}

#[test]
fn user_editable_rules() {
    let d = tmp();
    let mut files = base_files(7);
    files.push(FixFile::new("dxvk.conf", b"v1".to_vec()).mode(Mode::UserEditable));
    let m1 = manifest_for("test", "1.0.0", 1, &files);
    install(d.path(), &m1, &files);
    let mut files2 = base_files(7);
    files2.push(FixFile::new("dxvk.conf", b"v2".to_vec()).mode(Mode::UserEditable));
    let m2 = manifest_for("test", "1.1.0", 2, &files2);
    // unmodified → updated
    let p = plan_of(&input(d.path(), &m2, "pristine"));
    assert_eq!(paths(&p.replace), vec!["dxvk.conf"]);
    // modified → kept with a warning
    std::fs::write(rel_path(d.path(), "dxvk.conf"), b"mine").unwrap();
    let p = plan_of(&input(d.path(), &m2, "pristine"));
    assert_eq!(keep_reason(&p, "dxvk.conf"), Some(KeepReason::UserModified));
    assert_eq!(p.warnings.len(), 1);
    // repair: untouched unless ticked
    let mut i = input(d.path(), &m2, "pristine");
    i.mode = PlanMode::Repair;
    assert_eq!(
        keep_reason(&plan_of(&i), "dxvk.conf"),
        Some(KeepReason::UserModified)
    );
    i.restore_user_editable = BTreeSet::from(["dxvk.conf".to_string()]);
    assert_eq!(paths(&plan_of(&i).replace), vec!["dxvk.conf"]);
    // missing → installed
    std::fs::remove_file(rel_path(d.path(), "dxvk.conf")).unwrap();
    assert_eq!(
        paths(&plan_of(&input(d.path(), &m2, "pristine")).add),
        vec!["dxvk.conf"]
    );
}

#[test]
fn seed_rules() {
    let d = tmp();
    let mut files = base_files(8);
    files.push(FixFile::new("Data/seed.txt", b"seed v1".to_vec()).mode(Mode::Seed));
    let m = manifest_for("test", "1.0.0", 1, &files);
    install(d.path(), &m, &files);
    std::fs::write(rel_path(d.path(), "Data/seed.txt"), b"changed by player").unwrap();
    let mut files2 = base_files(8);
    files2.push(FixFile::new("Data/seed.txt", b"seed v2".to_vec()).mode(Mode::Seed));
    let m2 = manifest_for("test", "1.1.0", 2, &files2);
    for mode in [PlanMode::Update, PlanMode::Repair] {
        let mut i = input(d.path(), &m2, "pristine");
        i.mode = mode;
        assert_eq!(
            keep_reason(&plan_of(&i), "Data/seed.txt"),
            Some(KeepReason::Seed)
        );
    }
    std::fs::remove_file(rel_path(d.path(), "Data/seed.txt")).unwrap();
    let mut i = input(d.path(), &m2, "pristine");
    i.mode = PlanMode::Repair;
    assert_eq!(paths(&plan_of(&i).add), vec!["Data/seed.txt"]);
}

#[test]
fn obsolete_unmodified_deleted_modified_preserved_custom_dll_kept() {
    let d = tmp();
    let mut files = base_files(9);
    files.push(FixFile::new("Data/old-a.MPQ", det_bytes(90, 100)));
    files.push(FixFile::new("Data/old-b.MPQ", det_bytes(91, 100)));
    files.push(FixFile::new("old.dll", det_bytes(92, 100)));
    files.push(FixFile::new("Data/old-c.MPQ", det_bytes(93, 100)));
    let m = manifest_for("test", "1.0.0", 1, &files);
    install(d.path(), &m, &files);
    std::fs::write(rel_path(d.path(), "Data/old-b.MPQ"), b"modified").unwrap();
    std::fs::write(rel_path(d.path(), "old.dll"), b"custom").unwrap();
    let c = rel_path(d.path(), "Data/old-c.MPQ");
    std::fs::rename(&c, c.with_extension("MPQ.DISABLED")).unwrap();
    let m2 = manifest_for("test", "1.1.0", 2, &base_files(9));
    let p = plan_of(&input(d.path(), &m2, "pristine"));
    let del: Vec<(String, Op)> = p.delete.iter().map(|c| (c.path.clone(), c.op)).collect();
    assert!(del.contains(&("Data/old-a.MPQ".into(), Op::Delete)));
    assert!(del.contains(&("Data/old-b.MPQ".into(), Op::Preserve)));
    assert_eq!(del.len(), 2);
    assert_eq!(keep_reason(&p, "old.dll"), Some(KeepReason::ObsoleteKept));
    assert_eq!(
        keep_reason(&p, "Data/old-c.MPQ"),
        Some(KeepReason::ObsoleteKept)
    );
    bb_update::apply::apply(&bb_update::state::Meta::new(d.path()), &p, &opts()).unwrap();
    let pres = d.path().join(".bronzebeard/preserved/1.0.0/Data/old-b.MPQ");
    assert_eq!(std::fs::read(pres).unwrap(), b"modified");
    assert!(!rel_path(d.path(), "Data/old-a.MPQ").exists());
    assert!(rel_path(d.path(), "old.dll").exists());
}

#[test]
fn explicit_deletes() {
    let d = tmp();
    let files = base_files(10);
    let m = manifest_for("test", "1.0.0", 1, &files);
    install(d.path(), &m, &files);
    // files the launcher never owned (e.g. from an adopted folder)
    std::fs::write(rel_path(d.path(), "Data/patch-OLD.MPQ"), b"old patch").unwrap();
    std::fs::write(
        rel_path(d.path(), "Data/patch-OTHER.MPQ"),
        b"someone else's",
    )
    .unwrap();
    std::fs::write(rel_path(d.path(), "Data/patch-FORCE.MPQ"), b"whatever").unwrap();
    let mut m2 = manifest_for("test", "1.1.0", 2, &files);
    m2.deletes = vec![
        DeleteEntry {
            path: "Data/patch-OLD.MPQ".into(),
            sha256: vec![sha256_hex(b"old patch")],
            force: false,
        },
        DeleteEntry {
            path: "Data/patch-OTHER.MPQ".into(),
            sha256: vec![sha256_hex(b"old patch")],
            force: false,
        },
        DeleteEntry {
            path: "Data/patch-FORCE.MPQ".into(),
            sha256: vec![],
            force: true,
        },
        DeleteEntry {
            path: "Data/absent.MPQ".into(),
            sha256: vec![sha256_hex(b"x")],
            force: false,
        },
    ];
    let p = plan_of(&input(d.path(), &m2, "pristine"));
    assert_eq!(
        paths(&p.delete),
        vec!["Data/patch-FORCE.MPQ", "Data/patch-OLD.MPQ"]
    );
    assert_eq!(p.warnings.len(), 1);
    assert!(p.warnings[0].contains("patch-OTHER"));
}

#[test]
fn components_on_off() {
    let d = tmp();
    let mut files = base_files(11);
    files.push(
        FixFile::new("Interface/AddOns/Questie/Questie.toc", b"toc".to_vec())
            .component("addon.questie"),
    );
    files.push(
        FixFile::new("Interface/AddOns/Questie/Questie.lua", b"lua".to_vec())
            .component("addon.questie"),
    );
    let mut m = manifest_for("test", "1.0.0", 1, &files);
    m.components = vec![Component {
        id: "addon.questie".into(),
        title: "Questie".into(),
        description: String::new(),
        category: None,
        default: false,
        depends_on: vec![],
        profiles: None,
    }];
    install(d.path(), &m, &files);
    assert!(!rel_path(d.path(), "Interface/AddOns/Questie/Questie.toc").exists());
    let mut i = input(d.path(), &m, "pristine");
    i.components = BTreeSet::from(["addon.questie".to_string()]);
    let p = install_with(&i, &files);
    assert_eq!(p.add.len(), 2);
    // player adds a file inside the managed addon folder; and edits one owned file
    std::fs::write(
        rel_path(d.path(), "Interface/AddOns/Questie/mine.lua"),
        b"x",
    )
    .unwrap();
    std::fs::write(
        rel_path(d.path(), "Interface/AddOns/Questie/Questie.lua"),
        b"edited",
    )
    .unwrap();
    // disable → unmodified owned file deleted, modified preserved, player file untouched
    let p = plan_of(&input(d.path(), &m, "pristine"));
    let del: Vec<(String, Op)> = p.delete.iter().map(|c| (c.path.clone(), c.op)).collect();
    assert_eq!(
        del,
        vec![
            (
                "Interface/AddOns/Questie/Questie.lua".to_string(),
                Op::Preserve
            ),
            (
                "Interface/AddOns/Questie/Questie.toc".to_string(),
                Op::Delete
            )
        ]
    );
}

#[test]
fn profile_filter_and_sibling_reuse() {
    let base = tmp();
    let pristine = base.path().join("pristine");
    let hd = base.path().join("hd");
    let mut files = base_files(12);
    files.push(FixFile::new("Data/Patch-ZZ20.MPQ", det_bytes(120, 4000)).profile(&["hd"]));
    let m = manifest_for("test", "1.0.0", 1, &files);
    let p = install(&pristine, &m, &files);
    assert_eq!(p.add.len(), 3, "hd-only file not in pristine");
    let mut i = input(&hd, &m, "hd");
    i.siblings = vec![pristine.clone()];
    let p = plan_of(&i);
    assert_eq!(p.add.len(), 4);
    assert_eq!(p.objects.len(), 1, "only the hd file is downloaded");
    assert_eq!(p.download_bytes, 4000);
    assert_eq!(
        p.add
            .iter()
            .filter(|c| matches!(c.source, Some(Source::Local(_))))
            .count(),
        3
    );
}

#[test]
fn renamed_file_reuses_local_bytes() {
    let d = tmp();
    let files = base_files(13);
    let m = manifest_for("test", "1.0.0", 1, &files);
    install(d.path(), &m, &files);
    let mut files2 = base_files(13);
    let mut moved = files2.remove(2);
    moved.path = "Data/renamed.MPQ".into();
    moved.entry.path = "Data/renamed.MPQ".into();
    files2.push(moved);
    let m2 = manifest_for("test", "1.1.0", 2, &files2);
    let p = plan_of(&input(d.path(), &m2, "pristine"));
    assert_eq!(paths(&p.add), vec!["Data/renamed.MPQ"]);
    assert_eq!(paths(&p.delete), vec!["Data/common.MPQ"]);
    assert_eq!(p.download_bytes, 0);
}

#[test]
fn case_only_rename_is_not_deleted() {
    let d = tmp();
    let files = base_files(14);
    let m = manifest_for("test", "1.0.0", 1, &files);
    install(d.path(), &m, &files);
    let mut files2 = base_files(14);
    files2[2].path = "Data/COMMON.MPQ".into();
    files2[2].entry.path = "Data/COMMON.MPQ".into();
    let m2 = manifest_for("test", "1.1.0", 2, &files2);
    let p = plan_of(&input(d.path(), &m2, "pristine"));
    assert!(p.delete.is_empty(), "{:?}", p.delete);
}

#[test]
fn space_check_refuses_before_download() {
    let d = tmp();
    let files = base_files(15);
    let m = manifest_for("test", "1.0.0", 1, &files);
    let mut i = input(d.path(), &m, "pristine");
    i.free_space_override = Some(1024);
    let st = None;
    match bb_update::plan::plan(&i, st) {
        Err(Error::DiskSpace { needed, free }) => {
            assert_eq!(free, 1024);
            assert!(needed >= 10_000 + bb_update::plan::SPACE_MARGIN);
        }
        other => panic!("{other:?}"),
    }
    // without hard links the stage bytes count too
    i.free_space_override = Some(u64::MAX / 4);
    i.allow_hardlinks = false;
    let p = plan_of(&i);
    assert_eq!(p.stage_bytes, 10_000);
    i.allow_hardlinks = true;
    assert_eq!(plan_of(&i).stage_bytes, 0);
}

#[test]
fn verify_mode_reports_without_changing() {
    let d = tmp();
    let files = base_files(16);
    let m = manifest_for("test", "1.0.0", 1, &files);
    install(d.path(), &m, &files);
    std::fs::remove_file(rel_path(d.path(), "Data/common.MPQ")).unwrap();
    std::fs::write(rel_path(d.path(), "Ascension.exe"), b"x").unwrap();
    let before = tree_hashes(d.path());
    let mut i = input(d.path(), &m, "pristine");
    i.mode = PlanMode::Verify;
    let st = bb_update::state::State::load(&bb_update::state::Meta::new(d.path())).unwrap();
    let rt = tokio::runtime::Runtime::new().unwrap();
    let out = rt
        .block_on(bb_update::engine::run(&i, None, &opts()))
        .unwrap();
    assert_eq!(paths(&out.plan.add), vec!["Data/common.MPQ"]);
    assert_eq!(paths(&out.plan.replace), vec!["Ascension.exe"]);
    assert!(!out.applied);
    assert_eq!(tree_hashes(d.path()), before);
    assert_eq!(
        bb_update::state::State::load(&bb_update::state::Meta::new(d.path())).unwrap(),
        st
    );
}

#[test]
fn already_downloaded_object_is_reused() {
    let d = tmp();
    let files = base_files(17);
    let m = manifest_for("test", "1.0.0", 1, &files);
    put_objects(d.path(), &files[..1]);
    let p = plan_of(&input(d.path(), &m, "pristine"));
    assert_eq!(p.objects.len(), 2);
    assert_eq!(
        p.add
            .iter()
            .filter(|c| c.source == Some(Source::Downloaded))
            .count(),
        1
    );
}

#[test]
fn seed_folder_supplies_matching_files_and_is_never_written() {
    let d = tmp();
    let profile = d.path().join("profile");
    let seed = d.path().join("seed");
    let files = base_files(40);
    // seed: exe matches, dll same size but different bytes, MPQ matches, plus an unknown file
    let mut bad_dll = files[1].data.clone();
    bad_dll[7] ^= 0xff;
    bb_testkit::write_tree(
        &seed,
        &[
            ("Ascension.exe", files[0].data.clone()),
            ("Extensions.dll", bad_dll),
            ("Data/common.MPQ", files[2].data.clone()),
            ("Data/foreign.MPQ", b"not in manifest".to_vec()),
        ],
    );
    let before = tree_hashes(&seed);
    let m = manifest_for("test", "1.0.0", 1, &files);
    let mut i = input(&profile, &m, "pristine");
    i.seeds = vec![seed.clone()];
    i.hash_threads = 3;
    let p = plan_of(&i);
    assert_eq!(p.seed_files, 2);
    assert_eq!(p.seed_bytes, 3000 + 5000);
    assert_eq!(p.objects.len(), 1, "only the differing DLL is downloaded");
    assert_eq!(p.download_bytes, 2000);
    // place the one missing object, apply, compare
    put_objects(&profile, &files[1..2]);
    let p = plan_of(&i);
    assert_eq!(p.download_bytes, 0);
    bb_update::apply::apply(&bb_update::state::Meta::new(&profile), &p, &opts()).unwrap();
    let got = tree_hashes(&profile);
    for f in &files {
        assert_eq!(got.get(&f.path), Some(&f.entry.sha256), "{}", f.path);
    }
    assert_eq!(tree_hashes(&seed), before, "seed untouched");
    assert!(!profile.join("Data/foreign.MPQ").exists());
    // re-plan: up to date
    let again = plan_of(&i);
    assert!(!again.needs_update);
}

/// D-030 regression: adoption from a folder marked `.bronzebeard-baseline` copies, never
/// hard-links. Writing *into* an adopted profile file (as a careless tool would) must leave the
/// baseline file's bytes unchanged. Links stay allowed between launcher-managed profiles.
#[test]
fn adopted_baseline_files_are_copies_not_links() {
    use std::io::{Seek, SeekFrom, Write};
    let d = tmp();
    let baseline = d.path().join("baseline");
    let profile = d.path().join("standard");
    let files = base_files(41);
    let mut tree: Vec<(&str, Vec<u8>)> = files
        .iter()
        .map(|f| (f.path.as_str(), f.data.clone()))
        .collect();
    tree.push((
        ".bronzebeard-baseline",
        b"synthetic fixture baseline".to_vec(),
    ));
    bb_testkit::write_tree(&baseline, &tree);
    let before = tree_hashes(&baseline);
    let m = manifest_for("test", "1.0.0", 1, &files);
    let mut i = input(&profile, &m, "pristine");
    i.seeds = vec![baseline.clone()];
    let p = plan_of(&i);
    assert_eq!(p.download_bytes, 0, "everything comes from the baseline");
    assert!(p.seed_files > 0);
    bb_update::apply::apply(&bb_update::state::Meta::new(&profile), &p, &opts()).unwrap();
    // write in place into every adopted file (no rename): the baseline must not see it
    for f in &files {
        let mut h = std::fs::OpenOptions::new()
            .write(true)
            .open(rel_path(&profile, &f.path))
            .unwrap();
        h.seek(SeekFrom::Start(0)).unwrap();
        h.write_all(b"WRITTEN-INTO-PROFILE").unwrap();
        h.sync_all().unwrap();
    }
    assert_eq!(tree_hashes(&baseline), before, "baseline hashes unchanged");
    for f in &files {
        assert_eq!(
            sha256_hex(&std::fs::read(rel_path(&baseline, &f.path)).unwrap()),
            f.entry.sha256,
            "{}",
            f.path
        );
    }
    for c in p.add.iter() {
        assert!(
            !c.linkable,
            "{} would be hard-linked to the baseline",
            c.path
        );
    }

    // a second profile seeded from the first (sibling = launcher-managed) may still link
    let hd = d.path().join("ultra-hd");
    let fresh = d.path().join("fresh");
    let files2 = base_files(42);
    let m2 = manifest_for("test", "1.0.0", 1, &files2);
    install(&fresh, &m2, &files2);
    let mut j = input(&hd, &m2, "pristine");
    j.siblings = vec![fresh.clone()];
    let p2 = plan_of(&j);
    assert_eq!(p2.download_bytes, 0);
    if p2.hard_links {
        assert!(
            p2.add.iter().all(|c| c.linkable),
            "siblings keep hard links"
        );
    }
}

/// D-042: the installed release's `gameExe` is recorded in state.json (Play reads it from there); a channel flip to
/// Atherion.exe on an otherwise identical file set still rewrites the state, and flipping back clears it.
#[test]
fn game_exe_is_recorded_in_state() {
    use bb_update::state::{Meta, State};
    let d = tmp();
    let mut files = base_files(40);
    files.push(FixFile::new("Atherion.exe", det_bytes(44, 4000)).mode(Mode::Required));
    let m = manifest_for("test", "1.0.0", 1, &files);
    install(d.path(), &m, &files);
    let st = State::load(&Meta::new(d.path())).unwrap().unwrap();
    assert_eq!(
        st.game_exe, None,
        "no gameExe in the release: Ascension.exe"
    );
    let raw = std::fs::read_to_string(Meta::new(d.path()).state()).unwrap();
    assert!(!raw.contains("gameExe"), "absent field is not written");

    let mut flip = manifest_for("test", "1.0.0", 1, &files);
    flip.game_exe = Some(bb_manifest::GameExe::Atherion);
    let p = plan_of(&input(d.path(), &flip, "pristine"));
    assert!(!p.needs_update, "same files");
    assert!(p.needs_state_write, "the exe choice changed");
    install(d.path(), &flip, &files);
    let st = State::load(&Meta::new(d.path())).unwrap().unwrap();
    assert_eq!(st.game_exe, Some(bb_manifest::GameExe::Atherion));

    let p = plan_of(&input(d.path(), &m, "pristine"));
    assert!(p.needs_state_write);
    install(d.path(), &m, &files);
    let st = State::load(&Meta::new(d.path())).unwrap().unwrap();
    assert_eq!(st.game_exe, None);
}
