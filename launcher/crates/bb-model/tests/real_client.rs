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
    let (parts, groups) = dress::dress(&mut files, &t, &look, true).unwrap();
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

#[test]
#[ignore = "needs the player's client (BB_CLIENT) and BB_GLB_DIR"]
fn dresses_every_race_and_sex() {
    use bb_model::dress::{self, Look, Slot};
    let client = std::env::var("BB_CLIENT").expect("BB_CLIENT");
    let dir = std::env::var("BB_GLB_DIR").expect("BB_GLB_DIR");
    let mut files = ClientFiles::open(client.as_ref()).unwrap();
    let t = dress::Tables::load(&mut files).unwrap();
    for race in [1, 2, 3, 4, 5, 6, 7, 8, 10, 11] {
        for female in [false, true] {
            let look = Look {
                race, female, skin: 1, face: 1, hair_style: 2, hair_color: 1, facial_style: 1,
                items: vec![(Slot::Shoulders, 27540), (Slot::Chest, 26921), (Slot::Legs, 26923), (Slot::Hands, 26922),
                            (Slot::Feet, 26925), (Slot::MainHand, 25360)],
            };
            match dress::glb(&mut files, &t, &look) {
                Ok(glb) => std::fs::write(format!("{dir}/r{race}{}.glb", if female { "f" } else { "m" }), glb).unwrap(),
                Err(e) => println!("race {race} female {female}: {e}"),
            }
        }
    }
}

#[test]
#[ignore = "needs the player's client (BB_CLIENT)"]
fn inspects_a_weapon() {
    let client = std::env::var("BB_CLIENT").expect("BB_CLIENT");
    let mut files = ClientFiles::open(client.as_ref()).unwrap();
    let t = bb_model::dress::Tables::load(&mut files).unwrap();
    let d = &t.display[&25360];
    println!("display 25360: model {:?} tex {:?}", d.model, d.model_texture);
    let stem = d.model[0].rsplit_once('.').map_or(d.model[0].as_str(), |(s, _)| s).to_string();
    let m = bb_model::m2::parse_model(&files.read(&format!("Item/ObjectComponents/Weapon/{stem}.m2")).unwrap()).unwrap();
    for (i, tx) in m.textures.iter().enumerate() {
        println!("texture {i}: kind {} file {:?}", tx.kind, tx.file);
    }
    println!("lookup {:?}", m.texture_lookup);
    let mut g: Vec<_> = t.hair.iter().filter(|((r, s, _), _)| *r == 7 && *s == 1).map(|(k, v)| (k.2, v.0, v.1)).collect();
    g.sort();
    println!("gnome female hair (variation, geoset, scalp): {g:?}");
    let sk = bb_model::m2::parse_skin(&files.read("Character/Gnome/Female/GnomeFemale00.skin").unwrap()).unwrap();
    let mut ids: Vec<u16> = sk.submeshes.iter().map(|s| s.id).filter(|id| *id < 100).collect();
    ids.sort();
    ids.dedup();
    println!("gnome female group-0 submeshes {ids:?}");
}

#[test]
#[ignore = "needs the player's client (BB_CLIENT) and BB_GLB_DIR"]
fn dresses_capes_and_tabards() {
    use bb_model::dress::{self, Look, Slot};
    let client = std::env::var("BB_CLIENT").expect("BB_CLIENT");
    let dir = std::env::var("BB_GLB_DIR").expect("BB_GLB_DIR");
    let mut files = ClientFiles::open(client.as_ref()).unwrap();
    let t = dress::Tables::load(&mut files).unwrap();
    for (name, race, female, items) in [
        ("cape-hm", 1, false, vec![(Slot::Chest, 26921), (Slot::Legs, 26923), (Slot::Back, 20389), (Slot::Tabard, 52438)]),
        ("cape-of", 2, true, vec![(Slot::Chest, 26921), (Slot::Legs, 26923), (Slot::Back, 23074), (Slot::Tabard, 28598)]),
    ] {
        let look = Look { race, female, skin: 1, face: 1, hair_style: 2, hair_color: 1, facial_style: 1, items };
        let glb = dress::glb(&mut files, &t, &look).unwrap();
        std::fs::write(format!("{dir}/{name}.glb"), glb).unwrap();
        let g = dress::geosets(&t, &look);
        println!("{name}: cape group {:?}, tabard group {:?}", g.get(&15), g.get(&12));
    }
}

#[test]
#[ignore = "needs the player's client (BB_CLIENT)"]
fn lists_embedded_sequences() {
    let client = std::env::var("BB_CLIENT").expect("BB_CLIENT");
    let mut files = ClientFiles::open(client.as_ref()).unwrap();
    let names: std::collections::HashMap<u32, String> =
        files.dbc("AnimationData").unwrap().iter().map(|r| (r.u32(0), r.str(1).to_string())).collect();
    let m = files.read("Character/Human/Male/HumanMale.m2").unwrap();
    let u = |o: usize| u32::from_le_bytes(m[o..o + 4].try_into().unwrap());
    let (n, off) = (u(0x1C) as usize, u(0x20) as usize);
    let mut out = vec![];
    for i in 0..n {
        let o = off + i * 64;
        let id = u16::from_le_bytes([m[o], m[o + 1]]) as u32;
        let var = u16::from_le_bytes([m[o + 2], m[o + 3]]);
        let flags = u(o + 12);
        if var == 0 && flags & 0x20 != 0 {
            out.push(format!("{id}:{}({}ms)", names.get(&id).cloned().unwrap_or_default(), u(o + 4)));
        }
    }
    println!("{} embedded: {}", out.len(), out.join(" "));
}

#[test]
#[ignore = "needs the player's client (BB_CLIENT) and BB_GLB_DIR"]
fn exports_an_animated_look() {
    use bb_model::dress::{self, Look, Slot};
    let client = std::env::var("BB_CLIENT").expect("BB_CLIENT");
    let dir = std::env::var("BB_GLB_DIR").expect("BB_GLB_DIR");
    let mut files = ClientFiles::open(client.as_ref()).unwrap();
    let t = dress::Tables::load(&mut files).unwrap();
    let look = Look {
        race: 1, female: false, skin: 2, face: 3, hair_style: 5, hair_color: 2, facial_style: 3,
        items: vec![(Slot::Head, 38853), (Slot::Shoulders, 27540), (Slot::Chest, 26921), (Slot::Legs, 26923),
                    (Slot::Feet, 26925), (Slot::Hands, 26922), (Slot::Wrists, 26920), (Slot::Waist, 26919),
                    (Slot::Back, 20389), (Slot::MainHand, 25360)],
    };
    let glb = dress::glb_animated(&mut files, &t, &look).unwrap();
    println!("animated GLB {} bytes", glb.len());
    std::fs::write(format!("{dir}/animated.glb"), glb).unwrap();
}
