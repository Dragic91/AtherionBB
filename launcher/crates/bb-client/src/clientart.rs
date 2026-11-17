//! Client-art cache (D-032): the launcher UI's key art, class crests and icons are real WoW/Ascension
//! images, extracted at runtime from the player's own client into a local folder outside the app
//! bundle (`%LOCALAPPDATA%\Bronzebeard\Launcher\client-art`). A release build never contains them.
//!
//! Rust port of `launcher/tools/extract-client-art.py`: same list file (`tools/client-art.list`,
//! compiled in), same archive load order (the last archive that contains a path wins), same crop /
//! trim / `-sm` / `stitch` options. Archives are only read (mpqcli v0.12.0 `list` / `extract`). Output is PNG
//! (`<name>.png`, `<name>-sm.png`) + `manifest.json` (every file `origin: client`). The folder is
//! built beside the target and swapped in by rename, so a crash never leaves a half-written cache.
//!
//! `stitch=CxR` (zone paintings, P16.7): the MPQ path holds one `*`, replaced by `1..=C*R`; the tiles
//! (`tile=N` px square, default 256; larger tiles are box-downscaled) are laid out row by row on a
//! `C*N` x `R*N` canvas, then `crop` applies (world maps: `stitch=4x3 crop=0,0,1002,668`).

use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicUsize, Ordering};

use serde::Serialize;

use crate::blp::{self, Rgba};

/// The art list (our own text: MPQ paths + output names; no client data).
pub const ART_LIST: &str = include_str!("../../../tools/client-art.list");

/// SHA-256 of [`ART_LIST`]: kept in the cache's `manifest.json`; a launcher with another list re-extracts.
pub fn list_digest() -> String {
    bb_update::fsx::sha256_hex(ART_LIST.as_bytes())
}

/// Whether the cache in `dir` holds the art of this launcher's list (manifest written with [`list_digest`]).
pub fn cache_current(dir: &Path) -> bool {
    std::fs::read(dir.join("manifest.json"))
        .ok()
        .and_then(|b| serde_json::from_slice::<serde_json::Value>(&b).ok())
        .is_some_and(|m| m["list"].as_str() == Some(list_digest().as_str()))
}

#[derive(Debug, Clone, PartialEq)]
pub struct Entry {
    pub mpq: String,
    pub out: String,
    pub use_: String,
    pub crop: Option<[u32; 4]>,
    pub trim: bool,
    pub sm: Option<u32>,
    /// `stitch=CxR`: (columns, rows) of tiles; `mpq` then holds one `*` (tile number 1..=C*R).
    pub stitch: Option<(u32, u32)>,
    /// `tile=N`: tile edge in px (stitch only; default 256).
    pub tile: u32,
}

impl Entry {
    /// The archive paths this entry reads: the one BLP, or every tile of a stitched image (row by row).
    pub fn sources(&self) -> Vec<String> {
        match self.stitch {
            None => vec![self.mpq.clone()],
            Some((c, r)) => (1..=c * r)
                .map(|i| self.mpq.replace('*', &i.to_string()))
                .collect(),
        }
    }
}

/// Lay out decoded tiles (row by row) on a `cols*tile` x `rows*tile` opaque canvas.
pub fn stitch(tiles: &[Rgba], cols: u32, rows: u32, tile: u32) -> Result<Rgba, String> {
    if tiles.len() != (cols * rows) as usize {
        return Err(format!("stitch: {} tiles for {cols}x{rows}", tiles.len()));
    }
    let (w, h) = (cols * tile, rows * tile);
    let mut rgba = vec![0u8; (w * h * 4) as usize];
    for (i, t) in tiles.iter().enumerate() {
        if t.width != t.height || t.width < tile {
            return Err(format!(
                "stitch: tile {} is {}x{}, expected {tile}x{tile} or a larger square",
                i + 1,
                t.width,
                t.height
            ));
        }
        let t = if t.width > tile {
            t.downscale(tile)
        } else {
            t.clone()
        };
        let (ox, oy) = ((i as u32 % cols) * tile, (i as u32 / cols) * tile);
        for y in 0..tile {
            let src = (y * tile * 4) as usize;
            let dst = (((oy + y) * w + ox) * 4) as usize;
            rgba[dst..dst + (tile * 4) as usize]
                .copy_from_slice(&t.rgba[src..src + (tile * 4) as usize]);
        }
    }
    // world-map paintings are opaque (the Python tool pastes them on an RGB canvas)
    for p in rgba.as_chunks_mut::<4>().0 {
        p[3] = 255;
    }
    Ok(Rgba {
        width: w,
        height: h,
        rgba,
    })
}

/// Output names are `[a-z0-9-]` only (the shell's protocol handler serves nothing else).
pub fn name_ok(n: &str) -> bool {
    !n.is_empty()
        && n.len() <= 64
        && n.bytes()
            .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-')
}

pub fn parse_list(text: &str) -> Result<Vec<Entry>, String> {
    let mut v = vec![];
    for (n, line) in text.lines().enumerate() {
        let line = line.split('#').next().unwrap_or("").trim();
        if line.is_empty() {
            continue;
        }
        let cols: Vec<&str> = line.split('|').map(str::trim).collect();
        if cols.len() < 2 || !name_ok(cols[1]) {
            return Err(format!(
                "client-art.list:{}: expected 'MPQ path | output name | use'",
                n + 1
            ));
        }
        let mut e = Entry {
            mpq: cols[0].to_string(),
            out: cols[1].to_string(),
            use_: cols.get(2).unwrap_or(&"").to_string(),
            crop: None,
            trim: false,
            sm: None,
            stitch: None,
            tile: 256,
        };
        for tok in cols
            .get(3)
            .map(|s| s.split_whitespace().collect::<Vec<_>>())
            .unwrap_or_default()
        {
            let (k, val) = tok.split_once('=').unwrap_or((tok, ""));
            match k {
                "crop" => {
                    let p: Vec<u32> = val.split(',').filter_map(|x| x.parse().ok()).collect();
                    if p.len() != 4 {
                        return Err(format!("client-art.list:{}: crop=x0,y0,x1,y1", n + 1));
                    }
                    e.crop = Some([p[0], p[1], p[2], p[3]]);
                }
                "trim" => e.trim = true,
                "sm" => e.sm = val.parse().ok(),
                "stitch" => {
                    let cr = val
                        .split_once('x')
                        .and_then(|(c, r)| Some((c.parse::<u32>().ok()?, r.parse::<u32>().ok()?)))
                        .filter(|(c, r)| (1..=16).contains(c) && (1..=16).contains(r));
                    if cr.is_none() {
                        return Err(format!(
                            "client-art.list:{}: stitch=CxR (1..16 each)",
                            n + 1
                        ));
                    }
                    e.stitch = cr;
                }
                "tile" => match val.parse::<u32>() {
                    Ok(t) if (4..=2048).contains(&t) => e.tile = t,
                    _ => return Err(format!("client-art.list:{}: tile=4..2048", n + 1)),
                },
                _ => {}
            }
        }
        if e.stitch.is_some() != (e.mpq.matches('*').count() == 1) || e.mpq.matches('*').count() > 1
        {
            return Err(format!(
                "client-art.list:{}: a stitch entry needs exactly one '*' in its MPQ path (and only a stitch entry may have one)",
                n + 1
            ));
        }
        v.push(e);
    }
    Ok(v)
}

/// Load-order sort key (low first; the last archive containing a path wins).
fn load_key(rel: &str) -> (u8, usize, String) {
    let parts: Vec<&str> = rel.split(['/', '\\']).collect();
    let file = parts.last().unwrap_or(&"").to_lowercase();
    let name = file
        .rsplit_once('.')
        .map(|(a, _)| a.to_string())
        .unwrap_or(file);
    let in_locale = parts.len() > 1;
    let generic = if in_locale {
        name.replace(&parts[parts.len() - 2].to_lowercase(), "%")
    } else {
        name.clone()
    };
    const BASE: [&str; 4] = ["common", "common-2", "expansion", "lichking"];
    const LOC: [&str; 8] = [
        "backup-%",
        "base-%",
        "locale-%",
        "speech-%",
        "expansion-locale-%",
        "expansion-speech-%",
        "lichking-locale-%",
        "lichking-speech-%",
    ];
    const NUM: [&str; 8] = [
        "patch",
        "patch-%",
        "patch-2",
        "patch-%-2",
        "patch-3",
        "patch-%-3",
        "patch-4",
        "patch-5",
    ];
    if !in_locale && let Some(i) = BASE.iter().position(|b| *b == name) {
        return (0, i, String::new());
    }
    if in_locale && let Some(i) = LOC.iter().position(|b| *b == generic) {
        return (1, i, String::new());
    }
    if let Some(i) = NUM.iter().position(|b| *b == generic) {
        return (2, i, String::new());
    }
    (3, 0, name) // patch-A … patch-Z, patch-CA …: alphabetical
}

/// `Data\*.MPQ` and `Data\<xxXX>\*.MPQ` (other sub-folders are not loaded by the client), in load order.
pub fn archives(client: &Path) -> Vec<String> {
    let data = client.join("Data");
    let mut found = vec![];
    let is_mpq = |p: &Path| p.extension().is_some_and(|e| e.eq_ignore_ascii_case("mpq"));
    if let Ok(rd) = std::fs::read_dir(&data) {
        for e in rd.flatten() {
            let p = e.path();
            let name = e.file_name().to_string_lossy().to_string();
            if p.is_file() && is_mpq(&p) {
                found.push(name);
            } else if p.is_dir() {
                let b = name.as_bytes();
                let locale = b.len() == 4
                    && b[..2].iter().all(u8::is_ascii_lowercase)
                    && b[2..].iter().all(u8::is_ascii_uppercase);
                if locale && let Ok(sub) = std::fs::read_dir(&p) {
                    for s in sub.flatten() {
                        if s.path().is_file() && is_mpq(&s.path()) {
                            found.push(format!("{name}\\{}", s.file_name().to_string_lossy()));
                        }
                    }
                }
            }
        }
    }
    found.sort_by_key(|r| load_key(r));
    found
}

/// What reads the archives (mpqcli in the app; a fake in tests).
pub trait ArtSource: Sync {
    fn list(&self, archive: &Path) -> Result<Vec<String>, String>;
    /// Bytes of `inner` from `archive`.
    fn read(&self, archive: &Path, inner: &str, work: &Path) -> Result<Vec<u8>, String>;
}

pub struct MpqCliSource {
    pub exe: PathBuf,
}

fn quiet(c: &mut std::process::Command) {
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        c.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
    }
    #[cfg(not(windows))]
    let _ = c;
}

impl ArtSource for MpqCliSource {
    fn list(&self, archive: &Path) -> Result<Vec<String>, String> {
        crate::foreign::MpqLister::list(
            &crate::foreign::MpqCli {
                exe: self.exe.clone(),
            },
            archive,
        )
    }
    fn read(&self, archive: &Path, inner: &str, work: &Path) -> Result<Vec<u8>, String> {
        std::fs::create_dir_all(work).map_err(|e| e.to_string())?;
        let mut c = std::process::Command::new(&self.exe);
        c.arg("extract")
            .arg("-f")
            .arg(inner)
            .arg("-o")
            .arg(work)
            .arg(archive);
        quiet(&mut c);
        let out = c.output().map_err(|e| format!("mpqcli: {e}"))?;
        let file = walkdir::WalkDir::new(work)
            .into_iter()
            .flatten()
            .find(|e| e.file_type().is_file())
            .map(|e| e.into_path())
            .ok_or_else(|| {
                format!(
                    "mpqcli extract gave no file ({})",
                    String::from_utf8_lossy(&out.stderr).trim()
                )
            })?;
        std::fs::read(&file).map_err(|e| e.to_string())
    }
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ArtFile {
    pub source: String,
    pub archive: String,
    #[serde(rename = "use")]
    pub use_: String,
    pub width: u32,
    pub height: u32,
    pub bytes: u64,
    pub origin: &'static str,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ArtReport {
    pub written: usize,
    pub missing: Vec<String>,
    pub files: std::collections::BTreeMap<String, ArtFile>,
}

pub fn write_png(path: &Path, img: &Rgba) -> Result<(), String> {
    let f = std::fs::File::create(path).map_err(|e| e.to_string())?;
    let mut enc = png::Encoder::new(std::io::BufWriter::new(f), img.width, img.height);
    enc.set_depth(png::BitDepth::Eight);
    let opaque = img.opaque();
    let data: Vec<u8> = if opaque {
        enc.set_color(png::ColorType::Rgb);
        img.rgba
            .as_chunks::<4>()
            .0
            .iter()
            .flat_map(|p| [p[0], p[1], p[2]])
            .collect()
    } else {
        enc.set_color(png::ColorType::Rgba);
        img.rgba.clone()
    };
    let mut w = enc.write_header().map_err(|e| e.to_string())?;
    w.write_image_data(&data).map_err(|e| e.to_string())?;
    w.finish().map_err(|e| e.to_string())
}

/// Convert one decoded BLP the way the list says; returns the main image's size.
fn convert(img: Rgba, e: &Entry, dir: &Path) -> Result<(u32, u32, u64), String> {
    let mut img = img;
    if let Some([x0, y0, x1, y1]) = e.crop {
        img = img.crop(x0, y0, x1, y1);
    }
    if e.trim
        && !img.opaque()
        && let Some((x0, y0, x1, y1)) = img.opaque_bbox()
    {
        img = img.crop(x0, y0, x1, y1);
    }
    let main = dir.join(format!("{}.png", e.out));
    write_png(&main, &img)?;
    if let Some(w) = e.sm
        && img.width > w
    {
        write_png(&dir.join(format!("{}-sm.png", e.out)), &img.downscale(w))?;
    }
    let bytes = std::fs::metadata(&main).map(|m| m.len()).unwrap_or(0);
    Ok((img.width, img.height, bytes))
}

/// (archive, inner path, width, height, bytes) of one written entry, or why it failed.
type EntryResult = Result<(String, String, u32, u32, u64), String>;

/// Build the cache for `client` into `out` (replaced atomically). `progress(done, total)`.
pub fn extract(
    client: &Path,
    src: &dyn ArtSource,
    entries: &[Entry],
    out: &Path,
    progress: &(dyn Fn(usize, usize) + Sync),
) -> Result<ArtReport, String> {
    let order = archives(client);
    if order.is_empty() {
        return Err(format!(
            "no MPQ archives under {}",
            client.join("Data").display()
        ));
    }
    let wanted: std::collections::HashSet<String> = entries
        .iter()
        .flat_map(Entry::sources)
        .map(|p| p.to_lowercase())
        .collect();
    let mut winner: HashMap<String, (String, String)> = HashMap::new();
    for rel in &order {
        let names = src.list(&client.join("Data").join(rel))?;
        for p in names {
            if wanted.contains(&p.to_lowercase()) {
                winner.insert(p.to_lowercase(), (rel.clone(), p));
            }
        }
    }
    let parent = out.parent().ok_or("client-art folder has no parent")?;
    std::fs::create_dir_all(parent).map_err(|e| e.to_string())?;
    let stem = out
        .file_name()
        .map(|n| n.to_string_lossy().to_string())
        .unwrap_or_else(|| "client-art".into());
    let tmp = parent.join(format!("{stem}.new"));
    let work = parent.join(format!("{stem}.work"));
    let _ = std::fs::remove_dir_all(&tmp);
    let _ = std::fs::remove_dir_all(&work);
    std::fs::create_dir_all(&tmp).map_err(|e| e.to_string())?;

    let done = AtomicUsize::new(0);
    let next = AtomicUsize::new(0);
    let results: std::sync::Mutex<Vec<(usize, EntryResult)>> = Default::default();
    let threads = std::thread::available_parallelism()
        .map(|n| n.get())
        .unwrap_or(2)
        .min(4);
    std::thread::scope(|s| {
        for t in 0..threads {
            let (tmp, work, winner, results, done, next) =
                (&tmp, &work, &winner, &results, &done, &next);
            s.spawn(move || {
                loop {
                    let i = next.fetch_add(1, Ordering::SeqCst);
                    let Some(e) = entries.get(i) else { break };
                    let r = (|| {
                        let mut imgs = vec![];
                        let mut first = None;
                        for (k, path) in e.sources().iter().enumerate() {
                            let (rel, inner) =
                                winner.get(&path.to_lowercase()).ok_or_else(|| {
                                    if e.stitch.is_some() {
                                        format!("tile {path} not in any archive")
                                    } else {
                                        "not in any archive".to_string()
                                    }
                                })?;
                            let w = work.join(format!("{t}-{i}-{k}"));
                            let bytes = src.read(&client.join("Data").join(rel), inner, &w)?;
                            let _ = std::fs::remove_dir_all(&w);
                            imgs.push(blp::decode(&bytes)?);
                            first.get_or_insert((rel.replace('\\', "/"), inner.clone()));
                        }
                        let (rel, mut inner) = first.ok_or("entry has no source")?;
                        let img = match e.stitch {
                            Some((c, r)) => {
                                // source = tile 1's path with its number shown as the range
                                inner = e.mpq.replace('*', &format!("1..{}", c * r));
                                stitch(&imgs, c, r, e.tile)?
                            }
                            None => imgs.pop().ok_or("no image")?,
                        };
                        let (wd, ht, sz) = convert(img, e, tmp)?;
                        Ok::<_, String>((rel, inner, wd, ht, sz))
                    })();
                    results.lock().expect("results lock").push((i, r));
                    progress(done.fetch_add(1, Ordering::SeqCst) + 1, entries.len());
                }
            });
        }
    });
    let _ = std::fs::remove_dir_all(&work);

    let mut report = ArtReport {
        written: 0,
        missing: vec![],
        files: Default::default(),
    };
    let mut res = results.into_inner().expect("results lock");
    res.sort_by_key(|(i, _)| *i);
    for (i, r) in res {
        let e = &entries[i];
        match r {
            Ok((archive, source, width, height, bytes)) => {
                report.written += 1;
                report.files.insert(
                    e.out.clone(),
                    ArtFile {
                        source,
                        archive: format!("Data/{archive}"),
                        use_: e.use_.clone(),
                        width,
                        height,
                        bytes,
                        origin: "client",
                    },
                );
            }
            Err(err) => {
                tracing::warn!(entry = %e.mpq, error = %err, "client art entry failed");
                report.missing.push(e.mpq.clone());
            }
        }
    }
    let manifest = serde_json::json!({
        "origin": "client",
        "note": "client-origin art (D-032): extracted from this PC's own client; never commit, bundle or publish",
        "client": client.display().to_string(),
        "list": list_digest(),
        "files": report.files,
        "missing": report.missing,
    });
    std::fs::write(
        tmp.join("manifest.json"),
        serde_json::to_vec_pretty(&manifest).expect("json"),
    )
    .map_err(|e| e.to_string())?;
    // swap in: out → out.old, new → out, drop old
    let old = parent.join(format!("{stem}.old"));
    let _ = std::fs::remove_dir_all(&old);
    if out.exists() {
        std::fs::rename(out, &old).map_err(|e| format!("replacing {}: {e}", out.display()))?;
    }
    std::fs::rename(&tmp, out).map_err(|e| e.to_string())?;
    let _ = std::fs::remove_dir_all(&old);
    Ok(report)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_shipped_list_parses() {
        let e = parse_list(ART_LIST).unwrap();
        assert!(e.len() >= 40, "{}", e.len());
        assert!(e.iter().all(|x| name_ok(&x.out)));
        let ls = e.iter().find(|x| x.out == "ls-molten-core").unwrap();
        assert_eq!(ls.crop, Some([0, 256, 2048, 870]));
        assert_eq!(ls.sm, Some(720));
        assert!(e.iter().any(|x| x.trim));
    }

    #[test]
    fn names_are_restricted() {
        assert!(name_ok("ls-molten-core-sm"));
        for bad in ["", "../x", "A", "a.png", "a/b", "a\\b"] {
            assert!(!name_ok(bad), "{bad}");
        }
    }

    #[test]
    fn load_order_matches_the_python_tool() {
        let mut v = vec![
            "patch-B.MPQ",
            "patch.MPQ",
            "common.MPQ",
            "enUS\\locale-enUS.MPQ",
            "patch-A.MPQ",
            "patch-2.MPQ",
            "enUS\\patch-enUS.MPQ",
        ];
        v.sort_by_key(|r| load_key(r));
        assert_eq!(
            v,
            [
                "common.MPQ",
                "enUS\\locale-enUS.MPQ",
                "patch.MPQ",
                "enUS\\patch-enUS.MPQ",
                "patch-2.MPQ",
                "patch-A.MPQ",
                "patch-B.MPQ"
            ]
        );
    }

    struct Fake;
    impl ArtSource for Fake {
        fn list(&self, a: &Path) -> Result<Vec<String>, String> {
            let n = a.file_name().unwrap().to_string_lossy().to_string();
            Ok(match n.as_str() {
                "patch.MPQ" => vec!["Interface\\A.blp".into(), "Interface\\B.blp".into()],
                "patch-A.MPQ" => vec!["Interface\\A.blp".into()],
                _ => vec![],
            })
        }
        fn read(&self, a: &Path, inner: &str, _w: &Path) -> Result<Vec<u8>, String> {
            // 8x4 DXT1 image: red from patch-A (the winner), blue from patch.MPQ
            let red = a.file_name().unwrap() == "patch-A.MPQ";
            assert!(inner.starts_with("Interface\\"));
            let mut b = vec![0u8; 148 + 1024];
            b[..4].copy_from_slice(b"BLP2");
            b[8] = 2;
            b[12..16].copy_from_slice(&8u32.to_le_bytes());
            b[16..20].copy_from_slice(&4u32.to_le_bytes());
            b[20..24].copy_from_slice(&(1172u32).to_le_bytes());
            b[84..88].copy_from_slice(&16u32.to_le_bytes());
            let c: [u8; 2] = if red { [0x00, 0xF8] } else { [0x1F, 0x00] };
            for _ in 0..2 {
                b.extend_from_slice(&[c[0], c[1], 0, 0, 0, 0, 0, 0]);
            }
            Ok(b)
        }
    }

    /// `w`x`h` DXT1 BLP2 (multiples of 4), every pixel the RGB565 colour `c`.
    fn solid_blp(w: u32, h: u32, c: u16) -> Vec<u8> {
        let blocks = (w / 4) * (h / 4);
        let mut b = vec![0u8; 148 + 1024];
        b[..4].copy_from_slice(b"BLP2");
        b[8] = 2;
        b[12..16].copy_from_slice(&w.to_le_bytes());
        b[16..20].copy_from_slice(&h.to_le_bytes());
        b[20..24].copy_from_slice(&1172u32.to_le_bytes());
        b[84..88].copy_from_slice(&(blocks * 8).to_le_bytes());
        for _ in 0..blocks {
            b.extend_from_slice(&c.to_le_bytes());
            b.extend_from_slice(&[0, 0, 0, 0, 0, 0]);
        }
        b
    }

    #[test]
    fn the_shipped_list_stitches_the_three_zone_paintings() {
        let e = parse_list(ART_LIST).unwrap();
        for (out, zone) in [
            ("map-ironforge", "Ironforge"),
            ("map-dunmorogh", "DunMorogh"),
            ("map-dunkazad", "DunKazad"),
        ] {
            let m = e.iter().find(|x| x.out == out).expect(out);
            assert_eq!(m.stitch, Some((4, 3)), "{out}");
            assert_eq!(m.tile, 256);
            assert_eq!(m.crop, Some([0, 0, 1002, 668]));
            let s = m.sources();
            assert_eq!(s.len(), 12);
            assert_eq!(s[0], format!("Interface\\WorldMap\\{zone}\\{zone}1.blp"));
            assert_eq!(s[11], format!("Interface\\WorldMap\\{zone}\\{zone}12.blp"));
        }
    }

    #[test]
    fn stitch_options_are_checked() {
        let ok = parse_list("A\\B*.blp | m | x | stitch=2x2 tile=64 crop=0,0,100,90\n").unwrap();
        assert_eq!(ok[0].stitch, Some((2, 2)));
        assert_eq!(ok[0].tile, 64);
        assert_eq!(
            ok[0].sources(),
            ["A\\B1.blp", "A\\B2.blp", "A\\B3.blp", "A\\B4.blp"]
        );
        for bad in [
            "A\\B.blp | m | x | stitch=2x2",         // no '*'
            "A\\B*.blp | m | x |",                   // '*' without stitch
            "A\\B**.blp | m | x | stitch=2x2",       // two '*'
            "A\\B*.blp | m | x | stitch=0x2",        // empty grid
            "A\\B*.blp | m | x | stitch=4",          // not CxR
            "A\\B*.blp | m | x | stitch=2x2 tile=3", // tile too small
        ] {
            assert!(parse_list(bad).is_err(), "{bad}");
        }
    }

    #[test]
    fn stitch_lays_tiles_out_row_by_row() {
        let tile = |v: u8, n: u32| Rgba {
            width: n,
            height: n,
            rgba: [v, v, v, 7].repeat((n * n) as usize),
        };
        // 3x2 grid of 4 px tiles; tile 6 is 8 px and gets downscaled
        let tiles: Vec<Rgba> = (1..=6)
            .map(|i| tile(i * 10, if i == 6 { 8 } else { 4 }))
            .collect();
        let img = stitch(&tiles, 3, 2, 4).unwrap();
        assert_eq!((img.width, img.height), (12, 8));
        let px = |x: u32, y: u32| img.rgba[((y * 12 + x) * 4) as usize];
        assert_eq!(
            [px(0, 0), px(4, 0), px(11, 3), px(0, 4), px(5, 7), px(11, 7)],
            [10, 20, 30, 40, 50, 60]
        );
        assert!(img.opaque(), "world-map paintings are written as RGB");
        assert!(stitch(&tiles[..5], 3, 2, 4).is_err(), "tile count");
        assert!(
            stitch(&[tile(1, 2)], 1, 1, 4).is_err(),
            "tile smaller than tile="
        );
    }

    struct Tiles;
    impl ArtSource for Tiles {
        fn list(&self, _a: &Path) -> Result<Vec<String>, String> {
            Ok((1..=12)
                .map(|i| format!("Interface\\WORLDMAP\\Zone\\Zone{i}.blp"))
                .chain(["Interface\\WORLDMAP\\Gap\\Gap1.blp".to_string()])
                .collect())
        }
        fn read(&self, _a: &Path, inner: &str, _w: &Path) -> Result<Vec<u8>, String> {
            // tile n -> blue level n (RGB565 blue = low 5 bits)
            let n: u16 = inner
                .trim_start_matches("Interface\\WORLDMAP\\Zone\\Zone")
                .trim_start_matches("Interface\\WORLDMAP\\Gap\\Gap")
                .trim_end_matches(".blp")
                .parse()
                .unwrap();
            Ok(solid_blp(8, 8, n))
        }
    }

    #[test]
    fn extract_stitches_a_zone_painting() {
        let d = tempfile::tempdir().unwrap();
        let client = d.path().join("client");
        std::fs::create_dir_all(client.join("Data")).unwrap();
        std::fs::write(client.join("Data").join("patch.MPQ"), b"x").unwrap();
        // case differs from the listing (WorldMap vs WORLDMAP), as in the real client
        let entries = parse_list(
            "Interface\\WorldMap\\Zone\\Zone*.blp | map-zone | t | stitch=4x3 tile=8 crop=0,0,30,20\n\
             Interface\\WorldMap\\Gap\\Gap*.blp | map-gap | t | stitch=4x3 tile=8\n",
        )
        .unwrap();
        let out = d.path().join("client-art");
        let r = extract(&client, &Tiles, &entries, &out, &|_, _| {}).unwrap();
        assert_eq!(r.written, 1);
        assert_eq!(
            r.missing,
            ["Interface\\WorldMap\\Gap\\Gap*.blp"],
            "a missing tile fails the entry"
        );
        let f = &r.files["map-zone"];
        assert_eq!((f.width, f.height), (30, 20));
        assert_eq!(f.source, "Interface\\WorldMap\\Zone\\Zone1..12.blp");
        assert_eq!(f.archive, "Data/patch.MPQ");
        // decode the PNG back: tile k at column k%4, row k/4 has blue level k+1
        let dec = png::Decoder::new(std::io::BufReader::new(
            std::fs::File::open(out.join("map-zone.png")).unwrap(),
        ));
        let mut rd = dec.read_info().unwrap();
        let mut buf = vec![0; rd.output_buffer_size().unwrap()];
        let info = rd.next_frame(&mut buf).unwrap();
        assert_eq!(
            (info.width, info.height, info.color_type),
            (30, 20, png::ColorType::Rgb)
        );
        let blue = |x: usize, y: usize| buf[(y * 30 + x) * 3 + 2];
        let level = |n: u32| ((n * 527 + 23) >> 6) as u8; // 5-bit -> 8-bit, as blp::rgb565
        assert_eq!(blue(0, 0), level(1));
        assert_eq!(blue(29, 0), level(4));
        assert_eq!(blue(9, 9), level(6));
        assert_eq!(blue(0, 19), level(9));
        assert_eq!(blue(29, 19), level(12));
    }

    #[test]
    fn extract_picks_the_winning_archive_and_swaps_the_folder() {
        let d = tempfile::tempdir().unwrap();
        let client = d.path().join("client");
        std::fs::create_dir_all(client.join("Data").join("area-52")).unwrap();
        for f in ["patch.MPQ", "patch-A.MPQ", "area-52/patch-D.MPQ"] {
            std::fs::write(client.join("Data").join(f), b"x").unwrap();
        }
        let entries = parse_list("Interface\\A.blp | a | test | sm=4\nInterface\\B.blp | b | test\nInterface\\C.blp | c | missing\n").unwrap();
        let out = d.path().join("art").join("client-art");
        std::fs::create_dir_all(&out).unwrap();
        std::fs::write(out.join("stale.png"), b"old").unwrap();
        assert!(
            !cache_current(&out),
            "a cache without a list digest is stale"
        );
        let calls = AtomicUsize::new(0);
        let r = extract(&client, &Fake, &entries, &out, &|_, t| {
            assert_eq!(t, 3);
            calls.fetch_add(1, Ordering::SeqCst);
        })
        .unwrap();
        assert_eq!(calls.load(Ordering::SeqCst), 3);
        assert_eq!(r.written, 2);
        assert_eq!(r.missing, vec!["Interface\\C.blp".to_string()]);
        assert_eq!(r.files["a"].archive, "Data/patch-A.MPQ");
        assert_eq!(r.files["b"].archive, "Data/patch.MPQ");
        assert!(!out.join("stale.png").exists(), "old cache replaced");
        assert!(
            cache_current(&out),
            "a fresh cache records this launcher's list"
        );
        assert!(
            out.join("a.png").exists()
                && out.join("a-sm.png").exists()
                && out.join("b.png").exists()
        );
        let m: serde_json::Value =
            serde_json::from_slice(&std::fs::read(out.join("manifest.json")).unwrap()).unwrap();
        assert_eq!(m["origin"], "client");
        assert_eq!(m["files"]["a"]["origin"], "client");
        let png = std::fs::read(out.join("a.png")).unwrap();
        assert_eq!(&png[1..4], b"PNG");
        assert!(!d.path().join("art").join("client-art.new").exists());
        assert!(!d.path().join("art").join("client-art.work").exists());
    }
}
