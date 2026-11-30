//! T-MAN: manifest schema, validation and parse limits.

use super::*;
use proptest::prelude::*;

const H: &str = "0000000000000000000000000000000000000000000000000000000000000000";

fn file(path: &str) -> FileEntry {
    FileEntry {
        path: path.into(),
        size: 1,
        sha256: H.into(),
        mode: None,
        optional: false,
        component: None,
        profile: None,
        origin: Origin::Own,
        linkable: None,
    }
}

fn base() -> Manifest {
    Manifest {
        schema: 1,
        product: PRODUCT.into(),
        channel: "test".into(),
        version: "1.0.0".into(),
        sequence: 1,
        created_at: "2026-11-20T18:04:11Z".into(),
        expires_at: None,
        go_live: None,
        minimum_launcher_version: Some("0.3.0".into()),
        previous_version: None,
        rollback_of: None,
        requires: Requires::default(),
        clear_cache: false,
        game_exe: None,
        notes: String::new(),
        components: vec![],
        files: vec![
            file("Ascension.exe"),
            file("Data/patch-BB.MPQ"),
            file("Extensions.dll"),
        ],
        deletes: vec![],
    }
}

fn sorted(mut m: Manifest) -> Manifest {
    m.files
        .sort_by(|a, b| a.path.as_bytes().cmp(b.path.as_bytes()));
    m
}

fn v(m: &Manifest) -> Result<(), ManifestError> {
    validate(m, &ValidateOptions::default())
}

#[test]
fn base_is_valid_and_roundtrips() {
    let m = base();
    v(&m).unwrap();
    let bytes = m.to_json_bytes();
    let back = parse_validated(&bytes, &ValidateOptions::default()).unwrap();
    assert_eq!(back, m);
}

#[test]
fn spec_example_shape_parses() {
    let json = format!(
        r#"{{"schema":1,"product":"bronzebeard-client","channel":"stable","version":"1.0.0","sequence":17,
        "createdAt":"2026-11-20T18:04:11Z","expiresAt":null,"minimumLauncherVersion":"0.3.0","previousVersion":"0.9.4",
        "rollbackOf":null,"requires":{{"dbcSet":"x","serverCore":"4c45493"}},"clearCache":true,"notes":"n",
        "components":[{{"id":"addon.questie","title":"Questie","description":"d","category":"quests","default":false,
          "dependsOn":[],"profiles":["pristine","hd"]}},{{"id":"hd.reshade","title":"ReShade","default":false,"dependsOn":[],"profiles":["hd"]}}],
        "files":[
          {{"path":"Ascension.exe","size":7694848,"sha256":"{H}","mode":"required","origin":"own"}},
          {{"path":"Data/Patch-ZZ20.MPQ","size":9,"sha256":"{H}","origin":"thirdparty","profile":["hd"]}},
          {{"path":"Data/patch-BB.MPQ","size":1234567,"sha256":"{H}","origin":"own"}},
          {{"path":"Extensions.dll","size":1,"sha256":"{H}","mode":"required","origin":"client"}},
          {{"path":"Interface/AddOns/Questie/Questie.toc","size":900,"sha256":"{H}","optional":true,"component":"addon.questie","origin":"thirdparty"}},
          {{"path":"dxvk.conf","size":512,"sha256":"{H}","mode":"user-editable","origin":"thirdparty"}}
        ],
        "deletes":[{{"path":"Data/patch-OLD.MPQ","sha256":["{H}"],"force":false}}],
        "someFutureField":{{"x":1}}}}"#
    );
    let m = parse_validated(
        json.as_bytes(),
        &ValidateOptions {
            expected_channel: Some("stable".into()),
            now: None,
            product: None,
        },
    )
    .unwrap();
    assert_eq!(m.files.len(), 6);
    assert_eq!(m.files[0].mode(), Mode::Required);
    let none = BTreeSet::new();
    assert_eq!(m.targets("pristine", &none).count(), 4);
    assert_eq!(m.targets("hd", &none).count(), 5);
    let q: BTreeSet<String> = ["addon.questie".to_string()].into();
    assert_eq!(m.targets("pristine", &q).count(), 5);
}

#[test]
fn unknown_file_field_rejected_unknown_top_level_ignored() {
    let m = base();
    let mut val: serde_json::Value = serde_json::from_slice(&m.to_json_bytes()).unwrap();
    val["futureTop"] = serde_json::json!(true);
    assert!(parse(&serde_json::to_vec(&val).unwrap()).is_ok());
    val["files"][0]["executable"] = serde_json::json!(true);
    assert!(matches!(
        parse(&serde_json::to_vec(&val).unwrap()),
        Err(ManifestError::Json(_))
    ));
}

#[test]
fn schema_gate_and_body_cap() {
    assert_eq!(
        parse(br#"{"schema":2,"anything":"else"}"#),
        Err(ManifestError::LauncherTooOld(2))
    );
    assert!(matches!(parse(b"not json"), Err(ManifestError::Json(_))));
    let big = vec![b' '; MAX_BODY_BYTES + 1];
    assert_eq!(parse(&big), Err(ManifestError::TooLarge));
    // missing origin → reject
    let s = format!(
        r#"{{"schema":1,"product":"bronzebeard-client","channel":"test","version":"1.0.0","sequence":1,
        "createdAt":"2026-11-20T18:04:11Z","files":[{{"path":"Ascension.exe","size":1,"sha256":"{H}"}}]}}"#
    );
    assert!(matches!(parse(s.as_bytes()), Err(ManifestError::Json(_))));
}

#[test]
fn top_level_rules() {
    let mut m = base();
    m.product = "other".into();
    assert!(matches!(v(&m), Err(ManifestError::Product(_))));

    let mut m = base();
    m.channel = "beta".into();
    assert!(matches!(v(&m), Err(ManifestError::UnknownChannel(_))));

    let m = base();
    let e = validate(
        &m,
        &ValidateOptions {
            expected_channel: Some("stable".into()),
            now: None,
            product: None,
        },
    )
    .unwrap_err();
    assert_eq!(e.code(), "wrong_channel");

    for bad in ["1.0", "v1.0.0", "1.0.0+build", "01.0.0", ""] {
        let mut m = base();
        m.version = bad.into();
        assert!(matches!(v(&m), Err(ManifestError::Version(_))), "{bad}");
    }
    let mut m = base();
    m.version = "1.2.3-rc.1".into();
    v(&m).unwrap();

    let mut m = base();
    m.minimum_launcher_version = Some("x".into());
    assert!(matches!(v(&m), Err(ManifestError::Version(_))));

    for bad in ["2026-11-20", "2026-11-20T18:04:11+01:00", "yesterday"] {
        let mut m = base();
        m.created_at = bad.into();
        assert!(
            matches!(v(&m), Err(ManifestError::Timestamp { .. })),
            "{bad}"
        );
    }

    let mut m = base();
    m.expires_at = Some("2026-11-21T00:00:00Z".into());
    let before = OffsetDateTime::parse("2026-11-20T00:00:00Z", &Rfc3339).unwrap();
    let after = OffsetDateTime::parse("2026-11-22T00:00:00Z", &Rfc3339).unwrap();
    validate(
        &m,
        &ValidateOptions {
            expected_channel: None,
            now: Some(before),
            product: None,
        },
    )
    .unwrap();
    let e = validate(
        &m,
        &ValidateOptions {
            expected_channel: None,
            now: Some(after),
            product: None,
        },
    )
    .unwrap_err();
    assert_eq!(e.code(), "feed_stale");

    let mut m = base();
    m.notes = "x".repeat(MAX_NOTES_BYTES + 1);
    assert!(matches!(v(&m), Err(ManifestError::TextTooLong("notes"))));
}

#[test]
fn file_rules() {
    // empty
    let mut m = base();
    m.files.clear();
    assert!(matches!(v(&m), Err(ManifestError::FileCount(0))));
    // not sorted
    let mut m = base();
    m.files.swap(0, 1);
    assert!(matches!(v(&m), Err(ManifestError::NotSorted(_))));
    // exact duplicate is also "not sorted" (strict order)
    let mut m = base();
    m.files.insert(1, file("Ascension.exe"));
    assert!(matches!(v(&m), Err(ManifestError::NotSorted(_))));
    // case-insensitive duplicate
    let mut m = base();
    m.files.push(file("data/patch-bb.mpq"));
    assert!(matches!(
        v(&sorted(m)),
        Err(ManifestError::DuplicatePath(_))
    ));
    // file vs dir clash, also case-insensitive
    let mut m = base();
    m.files.push(file("Data"));
    assert!(matches!(v(&sorted(m)), Err(ManifestError::FileDirClash(_))));
    let mut m = base();
    m.files.push(file("ascension.exe/x"));
    assert!(matches!(v(&sorted(m)), Err(ManifestError::FileDirClash(_))));
    // bad path / protected
    for p in [
        "WTF/Config.wtf",
        "Data\\x",
        "CON",
        "a/../b",
        ".bronzebeard/x",
    ] {
        let mut m = base();
        m.files.push(file(p));
        assert!(
            matches!(v(&sorted(m)), Err(ManifestError::Path { .. })),
            "{p}"
        );
    }
    // size
    let mut m = base();
    m.files[1].size = MAX_SIZE + 1;
    assert!(matches!(v(&m), Err(ManifestError::Size(_))));
    let mut m = base();
    m.files[1].size = MAX_SIZE;
    v(&m).unwrap();
    // sha
    for bad in [&H[1..], &H.to_uppercase()[..], &format!("{}g", &H[1..])[..]] {
        let mut m = base();
        m.files[1].sha256 = bad.to_string();
        let r = v(&m);
        if bad == H.to_uppercase() {
            // all-zero has no letters: make a mixed-case one instead
            continue;
        }
        assert!(matches!(r, Err(ManifestError::Sha256(_))), "{bad}");
    }
    let mut m = base();
    m.files[1].sha256 = "A".repeat(64);
    assert!(matches!(v(&m), Err(ManifestError::Sha256(_))));
    // required files
    let mut m = base();
    m.files.retain(|f| f.path != "Extensions.dll");
    assert_eq!(v(&m), Err(ManifestError::MissingRequired("Extensions.dll")));
    let mut m = base();
    m.files.retain(|f| f.path != "Ascension.exe");
    assert_eq!(v(&m), Err(ManifestError::MissingRequired("Ascension.exe")));
    // profile values
    let mut m = base();
    m.files[1].profile = Some(vec!["ultra".into()]);
    assert!(matches!(v(&m), Err(ManifestError::Profile { .. })));
}

#[test]
fn component_rules() {
    let comp = |id: &str, deps: &[&str]| Component {
        id: id.into(),
        title: id.into(),
        description: String::new(),
        category: None,
        default: false,
        depends_on: deps.iter().map(|s| s.to_string()).collect(),
        profiles: None,
    };
    let mut m = base();
    m.components = vec![comp("addon.a", &["addon.b"]), comp("addon.b", &[])];
    v(&m).unwrap();
    let r = m.resolve_components(&["addon.a".to_string()].into());
    assert_eq!(r.len(), 2);

    for bad in ["", "Addon", "-x", "a b", &"a".repeat(65)] {
        let mut m = base();
        m.components = vec![comp(bad, &[])];
        assert!(
            matches!(v(&m), Err(ManifestError::ComponentId(_))),
            "{bad:?}"
        );
    }
    let mut m = base();
    m.components = vec![comp("a", &[]), comp("a", &[])];
    assert!(matches!(v(&m), Err(ManifestError::DuplicateComponent(_))));
    let mut m = base();
    m.components = vec![comp("a", &["zz"])];
    assert!(matches!(
        v(&m),
        Err(ManifestError::UnknownDependency { .. })
    ));
    let mut m = base();
    m.components = vec![comp("a", &["b"]), comp("b", &["c"]), comp("c", &["a"])];
    assert!(matches!(v(&m), Err(ManifestError::DependencyCycle(_))));
    let mut m = base();
    m.components = vec![comp("a", &["a"])];
    assert!(matches!(v(&m), Err(ManifestError::DependencyCycle(_))));

    // file → component linkage
    let mut m = base();
    m.components = vec![comp("addon.q", &[])];
    let mut f = file("Interface/AddOns/Q/Q.toc");
    f.optional = true;
    f.component = Some("addon.q".into());
    m.files.push(f.clone());
    v(&sorted(m.clone())).unwrap();
    let mut m2 = m.clone();
    m2.files.last_mut().unwrap().component = Some("addon.zz".into());
    assert!(matches!(
        v(&sorted(m2)),
        Err(ManifestError::UnknownComponent { .. })
    ));
    let mut m3 = m.clone();
    m3.files.last_mut().unwrap().optional = false;
    assert!(matches!(
        v(&sorted(m3)),
        Err(ManifestError::OptionalComponent(_))
    ));
    // core addon without component: managed ok, user-editable not
    let mut m4 = base();
    m4.files.push(file("Interface/AddOns/Core/Core.toc"));
    v(&sorted(m4.clone())).unwrap();
    m4.files.last_mut().unwrap().mode = Some(Mode::UserEditable);
    assert!(matches!(v(&sorted(m4)), Err(ManifestError::AddonMode(_))));
}

#[test]
fn delete_rules() {
    let mut m = base();
    m.deletes = vec![DeleteEntry {
        path: "Data/old.MPQ".into(),
        sha256: vec![H.into()],
        force: false,
    }];
    v(&m).unwrap();
    m.deletes[0].sha256.clear();
    assert!(matches!(v(&m), Err(ManifestError::DeleteNoHash(_))));
    m.deletes[0].force = true;
    v(&m).unwrap();
    m.deletes[0].path = "WTF/x".into();
    assert!(matches!(v(&m), Err(ManifestError::Path { .. })));
    m.deletes[0].path = "data/PATCH-bb.mpq".into();
    assert!(matches!(v(&m), Err(ManifestError::DeleteIsFile(_))));
    m.deletes[0].path = "Data/old.MPQ".into();
    m.deletes[0].sha256 = vec!["xyz".into()];
    assert!(matches!(v(&m), Err(ManifestError::Sha256(_))));
}

#[test]
fn profile_and_component_filter() {
    let mut f = file("Data/Patch-ZZ20.MPQ");
    let none = BTreeSet::new();
    assert!(f.applies_to("pristine", &none));
    f.profile = Some(vec!["hd".into()]);
    assert!(!f.applies_to("pristine", &none));
    assert!(f.applies_to("hd", &none));
    let mut g = file("Interface/AddOns/Q/Q.toc");
    g.optional = true;
    g.component = Some("addon.q".into());
    assert!(!g.applies_to("hd", &none));
    assert!(g.applies_to("hd", &["addon.q".to_string()].into()));
}

proptest! {
    #![proptest_config(ProptestConfig::with_cases(2000))]

    // Fuzz the path validator: never panics, and anything accepted obeys the invariants.
    #[test]
    fn path_validator_fuzz(s in "\\PC{0,240}") {
        if validate_path(&s).is_ok() {
            prop_assert!(!s.is_empty() && s.len() <= 220);
            prop_assert!(s.is_ascii() && !s.contains('\\') && !s.starts_with('/'));
            prop_assert!(s.split('/').all(|seg| !seg.is_empty() && seg != "." && seg != ".."));
            prop_assert!(path::protected_reason(&s).is_none());
        }
    }

    #[test]
    fn path_validator_fuzz_ascii(s in "[ -~]{0,80}") {
        let _ = validate_path(&s);
    }

    // Fuzz the parser with arbitrary bytes and with mutated valid manifests: never panics.
    #[test]
    fn parser_fuzz_bytes(b in proptest::collection::vec(any::<u8>(), 0..512)) {
        let _ = parse_validated(&b, &ValidateOptions::default());
    }

    #[test]
    fn parser_fuzz_mutation(idx in 0usize..2000, byte in any::<u8>()) {
        let mut b = base().to_json_bytes();
        let i = idx % b.len();
        b[i] = byte;
        let _ = parse_validated(&b, &ValidateOptions::default());
    }
}

/// D-036: the launcher-art product has its own rules, and each side refuses the other's manifest.
#[test]
fn launcher_art_product() {
    let art = |paths: &[&str]| {
        let mut m = base();
        m.product = ART_PRODUCT.into();
        m.files = paths.iter().map(|p| file(p)).collect();
        m
    };
    let opts = ValidateOptions {
        product: Some(ART_PRODUCT.into()),
        ..Default::default()
    };
    let ok = art(&["hero-a-poster.png", "hero-a.webm"]);
    validate(&ok, &opts).unwrap();
    assert_eq!(validate(&ok, &ValidateOptions::for_product_of(&ok)), Ok(()));
    // a game launcher (default options) refuses an art manifest, and the art layer refuses a game manifest
    assert!(matches!(v(&ok), Err(ManifestError::Product(_))));
    assert!(matches!(
        validate(&base(), &opts),
        Err(ManifestError::Product(_))
    ));
    // an unknown product is refused even when asked for
    let mut odd = base();
    odd.product = "other".into();
    assert!(matches!(
        validate(&odd, &ValidateOptions::for_product_of(&odd)),
        Err(ManifestError::Product(_))
    ));
    for bad in [
        &["Data/patch-Z.MPQ"][..],
        &["Ascension.exe"],
        &["hero.WEBM"],
        &["sub/hero.webm"],
        &["noext"],
        &[".webm"],
    ] {
        assert!(
            matches!(
                validate(&art(bad), &opts),
                Err(ManifestError::ArtLayer(_) | ManifestError::Path { .. })
            ),
            "{bad:?}"
        );
    }
    let mut prof = art(&["hero-a.webm"]);
    prof.files[0].profile = Some(vec!["hd".into()]);
    assert!(validate(&prof, &opts).is_err());
}

#[test]
fn go_live_field_round_trip_validation_and_liveness() {
    // absent: not serialised, so every release published before pre-download keeps its exact bytes
    let m = base();
    assert!(
        !String::from_utf8(m.to_json_bytes())
            .unwrap()
            .contains("goLive")
    );
    assert!(m.is_live_at(OffsetDateTime::UNIX_EPOCH));

    let mut s = base();
    s.go_live = Some("2026-11-20T18:00:00Z".into());
    let b = s.to_json_bytes();
    assert!(
        String::from_utf8(b.clone())
            .unwrap()
            .contains("\"goLive\": \"2026-11-20T18:00:00Z\"")
    );
    let back = parse_validated(&b, &ValidateOptions::default()).unwrap();
    assert_eq!(back, s);
    let at = |t: &str| OffsetDateTime::parse(t, &Rfc3339).unwrap();
    assert!(!back.is_live_at(at("2026-11-20T17:59:59Z")));
    assert!(back.is_live_at(at("2026-11-20T18:00:00Z")));
    assert!(back.is_live_at(at("2026-11-21T00:00:00Z")));

    // UTC "Z" only, like every other timestamp
    for bad in ["2026-11-20T19:00:00+01:00", "tomorrow", ""] {
        let mut x = base();
        x.go_live = Some(bad.into());
        assert!(
            matches!(
                validate(&x, &ValidateOptions::default()),
                Err(ManifestError::Timestamp {
                    field: "goLive",
                    ..
                })
            ),
            "{bad}"
        );
        assert!(
            !x.is_live_at(at("2100-01-01T00:00:00Z")),
            "an unreadable goLive never counts as live"
        );
    }
}

#[test]
fn launcher_without_go_live_reads_a_scheduled_manifest_as_an_ordinary_one() {
    // what a launcher built before the field sees: an unknown top-level key, ignored (forward compatibility)
    #[derive(serde::Deserialize)]
    #[serde(rename_all = "camelCase")]
    struct OldManifest {
        version: String,
        sequence: u64,
    }
    let mut s = base();
    s.go_live = Some("2026-11-20T18:00:00Z".into());
    let old: OldManifest = serde_json::from_slice(&s.to_json_bytes()).unwrap();
    assert_eq!((old.version.as_str(), old.sequence), ("1.0.0", 1));
}

/// D-042: `gameExe` names the game executable a release starts. Absent = Ascension.exe and not serialised (existing
/// releases keep their exact signed bytes); only the two known names parse.
#[test]
fn game_exe_field_round_trip_and_values() {
    let m = base();
    assert_eq!(m.game_exe, None);
    assert_eq!(m.game_exe(), GameExe::Ascension);
    assert!(
        !String::from_utf8(m.to_json_bytes())
            .unwrap()
            .contains("gameExe")
    );

    let mut a = base();
    a.game_exe = Some(GameExe::Atherion);
    a.files.push(file("Atherion.exe"));
    let a = sorted(a);
    let b = a.to_json_bytes();
    assert!(
        String::from_utf8(b.clone())
            .unwrap()
            .contains("\"gameExe\": \"Atherion.exe\"")
    );
    let back = parse_validated(&b, &ValidateOptions::default()).unwrap();
    assert_eq!(back.game_exe(), GameExe::Atherion);
    assert_eq!(back, a);

    // explicit Ascension.exe is kept as written
    let mut e = base();
    e.game_exe = Some(GameExe::Ascension);
    assert_eq!(
        parse_validated(&e.to_json_bytes(), &ValidateOptions::default())
            .unwrap()
            .game_exe,
        Some(GameExe::Ascension)
    );

    // an unknown exe name is not a valid manifest (never start something the launcher does not know)
    let txt = String::from_utf8(a.to_json_bytes())
        .unwrap()
        .replace("Atherion.exe\"", "cmd.exe\"");
    assert!(matches!(
        parse_validated(txt.as_bytes(), &ValidateOptions::default()),
        Err(ManifestError::Json(_))
    ));

    for (s, g) in [
        ("Ascension.exe", Some(GameExe::Ascension)),
        ("atherion.EXE", Some(GameExe::Atherion)),
        (" Atherion.exe ", Some(GameExe::Atherion)),
        ("Wow.exe", None),
        ("Atherion", None),
        ("", None),
    ] {
        assert_eq!(GameExe::parse(s), g, "{s:?}");
    }
    assert_eq!(GameExe::Atherion.to_string(), "Atherion.exe");
}

/// D-042 required files per exe: an Ascension.exe release (the default) still needs Ascension.exe + Extensions.dll
/// exactly as before; an Atherion.exe release needs Atherion.exe and nothing else (no Extensions.dll), and may keep
/// the 32-bit files for rollback.
#[test]
fn required_files_follow_the_game_exe() {
    assert_eq!(GameExe::Ascension.required_files(), &REQUIRED_FILES[..]);
    assert_eq!(REQUIRED_FILES, ["Ascension.exe", "Extensions.dll"]);
    assert_eq!(GameExe::Atherion.required_files(), &["Atherion.exe"][..]);

    // Atherion.exe selected but not shipped
    let mut m = base();
    m.game_exe = Some(GameExe::Atherion);
    assert_eq!(v(&m), Err(ManifestError::MissingRequired("Atherion.exe")));
    // shipped beside the 32-bit client (the transition release)
    m.files.push(file("Atherion.exe"));
    let m = sorted(m);
    v(&m).unwrap();
    // the 64-bit client alone: no Ascension.exe, no Extensions.dll
    let mut only = m.clone();
    only.files
        .retain(|f| f.path != "Ascension.exe" && f.path != "Extensions.dll");
    v(&only).unwrap();
    // the same files without gameExe fall back to the Ascension rules
    let mut def = only.clone();
    def.game_exe = None;
    assert_eq!(
        v(&def),
        Err(ManifestError::MissingRequired("Ascension.exe"))
    );
    // the art layer never carries a game exe
    let mut art = base();
    art.product = ART_PRODUCT.into();
    art.files = vec![file("hero-a.webm")];
    art.game_exe = Some(GameExe::Atherion);
    assert!(matches!(
        validate(&art, &ValidateOptions::for_product_of(&art)),
        Err(ManifestError::ArtLayer(_))
    ));
}

#[test]
fn launcher_without_game_exe_reads_an_atherion_manifest_as_an_ordinary_one() {
    #[derive(serde::Deserialize)]
    #[serde(rename_all = "camelCase")]
    struct OldManifest {
        version: String,
    }
    let mut s = base();
    s.game_exe = Some(GameExe::Atherion);
    let old: OldManifest = serde_json::from_slice(&s.to_json_bytes()).unwrap();
    assert_eq!(old.version, "1.0.0");
}
