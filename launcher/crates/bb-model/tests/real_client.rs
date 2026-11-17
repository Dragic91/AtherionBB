//! Against the player's real client (never in CI): `BB_CLIENT=E:\Bronzebeard\game\profiles\standard
//! cargo test -p bb-model --test real_client -- --ignored --nocapture`.

use bb_model::{ClientFiles, char_sections, glb, item_display_info, m2};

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

    // the dressed human male as GLB: body skin = composited texture, hair = CharSections section 3
    let model = m2::parse_model(&files.read("Character/Human/Male/HumanMale.m2").unwrap()).unwrap();
    let skin = m2::parse_skin(&files.read("Character/Human/Male/HumanMale00.skin").unwrap()).unwrap();
    println!("HumanMale: {} vertices, {} textures, {} submeshes, {} batches", model.vertices.len(), model.textures.len(), skin.submeshes.len(), skin.batches.len());
    let hair = sections.iter().find(|s| s.race == 1 && s.sex == 0 && s.section == 3 && s.variation == 1 && s.color == 0).map(|s| s.texture[0].clone());
    let kinds: Vec<u32> = model.textures.iter().map(|t| t.kind).collect();
    let files_ref = std::cell::RefCell::new(files);
    let out = glb::export(&model, &skin, |id| m2::default_geoset(id, 1), |i| match kinds[i] {
        1 => Some(body.clone()),
        6 => hair.as_deref().and_then(|h| files_ref.borrow_mut().texture(h).ok()),
        0 => files_ref.borrow_mut().texture(&model.textures[i].file).ok(),
        _ => None,
    });
    println!("GLB {} bytes", out.len());
    if let Ok(dir) = std::env::var("BB_GLB") {
        std::fs::write(&dir, &out).unwrap();
        println!("wrote {dir}");
    }
}
