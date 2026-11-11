//! T-FOREIGN with real archives: fixture MPQs built by the pinned mpqcli v0.12.0 (D-017a), one
//! with a `DBFilesClient\` entry (flagged) and one without (listed, not flagged). Skips with a
//! message when mpqcli is not installed (CI without the owner's tools folder).

use std::collections::HashSet;
use std::path::Path;

use bb_client::foreign::{self, MpqLister};

fn mpqcli() -> Option<foreign::MpqCli> {
    foreign::find_mpqcli(None)
}

fn make_mpq(cli: &foreign::MpqCli, src: &Path, out: &Path) {
    let st = std::process::Command::new(&cli.exe)
        .arg("create")
        .arg("-g")
        .arg("wow-wotlk")
        .arg("-o")
        .arg(out)
        .arg(src)
        .output()
        .expect("run mpqcli");
    assert!(st.status.success(), "mpqcli create failed: {st:?}");
}

#[test]
fn fixture_mpq_with_dbfilesclient_is_flagged() {
    let Some(cli) = mpqcli() else {
        eprintln!(
            "SKIP: mpqcli v0.12.0 not found (BB_MPQCLI or E:\\Bronzebeard\\tools\\mpqcli\\v0.12.0)"
        );
        return;
    };
    let t = tempfile::tempdir().unwrap();
    let a = t.path().join("a");
    std::fs::create_dir_all(a.join("DBFilesClient")).unwrap();
    std::fs::write(a.join("DBFilesClient").join("Spell.dbc"), b"WDBC fixture").unwrap();
    std::fs::create_dir_all(a.join("Interface")).unwrap();
    std::fs::write(a.join("Interface").join("x.lua"), b"-- x").unwrap();
    let b = t.path().join("b");
    std::fs::create_dir_all(b.join("Textures")).unwrap();
    std::fs::write(b.join("Textures").join("t.blp"), b"BLP2").unwrap();

    let root = t.path().join("profile");
    std::fs::create_dir_all(root.join("Data")).unwrap();
    make_mpq(&cli, &a, &root.join("Data").join("patch-Q.MPQ"));
    make_mpq(&cli, &b, &root.join("Data").join("Patch-ZZ99.MPQ"));
    // a manifest archive (known) is never reported, even with DBCs
    make_mpq(&cli, &a, &root.join("Data").join("patch-M.MPQ"));

    let names = cli.list(&root.join("Data").join("patch-Q.MPQ")).unwrap();
    assert!(
        names
            .iter()
            .any(|n| n.eq_ignore_ascii_case("DBFilesClient\\Spell.dbc")),
        "{names:?}"
    );

    let known: HashSet<String> = ["Data/patch-M.MPQ"]
        .iter()
        .map(|p| bb_manifest::path::fold(p))
        .collect();
    let rep = foreign::scan(&root, &known, Some(&cli)).unwrap();
    let listed: Vec<&str> = rep.archives.iter().map(|a| a.path.as_str()).collect();
    assert_eq!(listed, vec!["Data/Patch-ZZ99.MPQ", "Data/patch-Q.MPQ"]);
    let flagged: Vec<&str> = rep.flagged().map(|a| a.path.as_str()).collect();
    assert_eq!(flagged, vec!["Data/patch-Q.MPQ"]);
    let q = &rep.archives[1];
    assert_eq!(q.dbc_entries.as_ref().unwrap().len(), 1);
    eprintln!("T-FOREIGN: {}", serde_json::to_string(&rep).unwrap());

    foreign::disable(&root, "Data/patch-Q.MPQ", &known).unwrap();
    assert!(
        foreign::scan(&root, &known, Some(&cli))
            .unwrap()
            .flagged()
            .next()
            .is_none()
    );
}
