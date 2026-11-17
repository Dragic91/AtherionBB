//! Against the player's real client (never in CI): `BB_CLIENT=E:\Bronzebeard\game\profiles\standard
//! cargo test -p bb-model --test real_client -- --ignored --nocapture`.

use bb_model::{ClientFiles, char_sections, item_display_info};

#[test]
#[ignore = "needs the player's client (BB_CLIENT)"]
fn reads_models_and_tables_from_the_client() {
    let client = std::env::var("BB_CLIENT").expect("BB_CLIENT");
    let t = std::time::Instant::now();
    let mut files = ClientFiles::open(client.as_ref()).unwrap();
    println!("{} archives opened in {:?}", files.archives().len(), t.elapsed());

    let body = files.read("Character/Human/Male/HumanMale.m2").unwrap();
    assert_eq!(&body[..4], b"MD20");
    assert_eq!(u32::from_le_bytes(body[4..8].try_into().unwrap()), 264, "WotLK M2 version");

    let idi = files.dbc("ItemDisplayInfo").unwrap();
    println!("ItemDisplayInfo: {} rows x {} fields", idi.len(), idi.field_count());
    assert!(idi.field_count() >= 25);
    let rows = item_display_info(&idi);
    let helms = rows.values().filter(|r| r.model[0].to_lowercase().starts_with("helm_")).count();
    println!("{} display rows, {helms} helm models", rows.len());
    assert!(helms > 100);

    let cs = files.dbc("CharSections").unwrap();
    println!("CharSections: {} rows x {} fields", cs.len(), cs.field_count());
    let sections = char_sections(&cs);
    let human_male_skin = sections.iter().find(|s| s.race == 1 && s.sex == 0 && s.section == 0).unwrap();
    println!("human male skin texture: {}", human_male_skin.texture[0]);
    files.read(&human_male_skin.texture[0]).unwrap();

    // a dressed body texture: the first display row with a plate chest + legs texture
    let chest = rows.values().filter(|r| r.texture[3].contains("Plate") && !r.texture[5].is_empty()).min_by_key(|r| r.id).unwrap();
    println!("dressing display {}: torso {} / legs {}", chest.id, chest.texture[3], chest.texture[5]);
    let body = files.body_texture(&sections, 1, false, 0, &[chest]).unwrap();
    println!("body texture {}x{}", body.width, body.height);
    if let Ok(out) = std::env::var("BB_OUT") {
        bb_client::clientart::write_png(std::path::Path::new(&out), &body).unwrap();
        println!("wrote {out}");
    }
}

#[test]
#[ignore = "needs the player's client (BB_CLIENT)"]
fn dresses_a_full_look() {
    use bb_model::dress::{self, Look, Slot};
    let client = std::env::var("BB_CLIENT").expect("BB_CLIENT");
    let mut files = ClientFiles::open(client.as_ref()).unwrap();
    let t = dress::Tables::load(&mut files).unwrap();
    // Judgement (paladin tier 2) + Ashkandi, display ids from bb_world item_template
    let look = Look {
        race: 1, female: false, skin: 2, face: 3, hair_style: 5, hair_color: 2, facial_style: 3,
        items: vec![(Slot::Head, 38853), (Slot::Shoulders, 27540), (Slot::Chest, 26921), (Slot::Legs, 26923),
                    (Slot::Feet, 26925), (Slot::Hands, 26922), (Slot::Wrists, 26920), (Slot::Waist, 26919),
                    (Slot::MainHand, 25360)],
    };
    let (parts, groups) = dress::dress(&mut files, &t, &look).unwrap();
    for p in &parts {
        println!("{}: {} vertices at {:?}", p.name, p.model.vertices.len(), p.offset);
    }
    let mut g: Vec<_> = groups.iter().map(|(k, v)| (*k, *v)).collect();
    g.sort();
    println!("geosets {g:?}");
    let glb = dress::glb(&mut files, &t, &look).unwrap();
    if let Ok(out) = std::env::var("BB_GLB") {
        std::fs::write(&out, &glb).unwrap();
        println!("wrote {out} ({} bytes)", glb.len());
    }
}

#[test]
#[ignore = "needs the player's client (BB_CLIENT)"]
fn lists_body_attachments() {
    let client = std::env::var("BB_CLIENT").expect("BB_CLIENT");
    let mut files = ClientFiles::open(client.as_ref()).unwrap();
    let m = bb_model::m2::parse_model(&files.read("Character/Human/Male/HumanMale.m2").unwrap()).unwrap();
    println!("bones {} stand {}", m.bone_pivots.len(), m.stand.len());
    for (i, k) in m.stand.iter().enumerate() {
        let big = k.translation.iter().chain(k.scale.iter()).any(|v| v.abs() > 10.0 || v.is_nan());
        if big || i < 3 {
            println!("bone {i} parent {} t {:?} r {:?} s {:?}", k.parent, k.translation, k.rotation, k.scale);
        }
    }
    for b in [0usize, 1, 147, 203, 209, 212, 218, 219] {
        println!("bone {b} pivot {:?}", m.bone_pivots.get(b));
    }
}
