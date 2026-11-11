#![allow(dead_code)]

use std::path::Path;

use bb_manifest::Manifest;
use bb_testkit::FixFile;
use bb_update::apply::{self, ApplyOptions};
use bb_update::plan::{self, Plan, PlanInput};
use bb_update::state::{Meta, State};

pub fn base_files(seed: u64) -> Vec<FixFile> {
    vec![
        FixFile::new("Ascension.exe", bb_testkit::det_bytes(seed, 3000))
            .mode(bb_manifest::Mode::Required),
        FixFile::new("Extensions.dll", bb_testkit::det_bytes(seed + 1, 2000))
            .mode(bb_manifest::Mode::Required),
        FixFile::new("Data/common.MPQ", bb_testkit::det_bytes(seed + 2, 5000)),
    ]
}

pub fn put_objects(root: &Path, files: &[FixFile]) {
    let meta = Meta::new(root);
    std::fs::create_dir_all(meta.downloads()).unwrap();
    for f in files {
        std::fs::write(meta.object(&f.entry.sha256), &f.data).unwrap();
    }
}

pub fn opts() -> ApplyOptions {
    ApplyOptions {
        rename_delay: std::time::Duration::from_millis(10),
        ..Default::default()
    }
}

pub fn input<'a>(root: &'a Path, m: &'a Manifest, profile: &'a str) -> PlanInput<'a> {
    let mut i = PlanInput::new(root, m, profile);
    i.free_space_override = Some(u64::MAX / 4);
    i
}

pub fn plan_of(i: &PlanInput<'_>) -> Plan {
    let st = State::load(&Meta::new(i.root)).unwrap();
    plan::plan(i, st.as_ref()).unwrap()
}

/// Offline install: objects pre-placed in downloads/, then plan + apply.
pub fn install_with(i: &PlanInput<'_>, files: &[FixFile]) -> Plan {
    put_objects(i.root, files);
    let p = plan_of(i);
    apply::apply(&Meta::new(i.root), &p, &opts()).unwrap();
    p
}

pub fn install(root: &Path, m: &Manifest, files: &[FixFile]) -> Plan {
    install_with(&input(root, m, "pristine"), files)
}

pub fn paths(cs: &[bb_update::plan::Change]) -> Vec<String> {
    let mut v: Vec<String> = cs.iter().map(|c| c.path.clone()).collect();
    v.sort();
    v
}

pub fn keep_reason(p: &Plan, path: &str) -> Option<bb_update::plan::KeepReason> {
    p.keep.iter().find(|k| k.path == path).map(|k| k.reason)
}

pub fn expected_tree(
    files: &[FixFile],
    extra: &[(&str, &[u8])],
) -> std::collections::BTreeMap<String, String> {
    let mut m: std::collections::BTreeMap<String, String> = files
        .iter()
        .map(|f| (f.path.clone(), f.entry.sha256.clone()))
        .collect();
    for (p, d) in extra {
        m.insert(p.to_string(), bb_testkit::sha256_hex(d));
    }
    m
}
