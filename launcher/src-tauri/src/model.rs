//! Armory 3D models at runtime (docs/systems/ARMORY-3D.md, D-032). The UI asks for a dressed character as one GLB:
//! `http://bbmodel.localhost/look.glb?race=3&female=0&skin=2&face=5&hair=7&haircolor=2&facial=4&items=head:17805,chest:27266`
//! (the `bbmodel` URI scheme, next to `bbart`). A weapon may carry its enchant as a third part, `mainhand:23543:1900`
//! (SpellItemEnchantment id): its glow is written into the GLB as `extras.bbGlow` on the weapon node (bb-model `glow`). The shell builds it with `bb-model` from the player's own client
//! (the profile `art::source_profile` picks), read-only. Nothing of it is bundled or uploaded: GLBs live in memory
//! (LRU, [`MEM_CAP`]) and in `%LOCALAPPDATA%\Bronzebeard\Launcher\model-cache\` only.
//!
//! The Talent Builder reads its trees from the same open client (`talent_data`, bb-model `talents`; Spell.dbc is
//! read once, then dropped) and its icons from `http://bbmodel.localhost/spellicon/<SpellIcon id>.png`.
//!
//! Opening the client's MPQ chain takes ~30 s, so it happens once, on a background thread, the first time the
//! Armory asks (`model_status { start: true }`); until it is ready a look that is not cached answers 503.

use std::collections::{HashMap, VecDeque};
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex};
use std::time::Instant;

use bb_model::ClientFiles;
use bb_model::dress::{self, Look, Slot, Tables};
use serde_json::{Value, json};
use tauri::http::{Request, Response, StatusCode, header};
use tauri::{AppHandle, Manager, UriSchemeResponder};

pub const SCHEME: &str = "bbmodel";
/// GLBs kept in memory (a look is 1-6 MB).
pub const MEM_CAP: usize = 20;
/// GLB files kept in the disk cache (oldest dropped first).
pub const DISK_CAP: usize = 200;
/// Disk cache entries are tied to this launcher build (a new dressing recipe never serves an old GLB).
const RECIPE: &str = concat!(env!("CARGO_PKG_VERSION"), "-animated-glow1");

/// Query key per slot, in the canonical order (also the order the cache key lists them).
const SLOTS: [(&str, Slot); 13] = [
    ("head", Slot::Head),
    ("shoulders", Slot::Shoulders),
    ("shirt", Slot::Shirt),
    ("chest", Slot::Chest),
    ("waist", Slot::Waist),
    ("legs", Slot::Legs),
    ("feet", Slot::Feet),
    ("wrists", Slot::Wrists),
    ("hands", Slot::Hands),
    ("back", Slot::Back),
    ("mainhand", Slot::MainHand),
    ("offhand", Slot::OffHand),
    ("tabard", Slot::Tabard),
];

fn slot_key(slot: Slot) -> &'static str {
    SLOTS
        .iter()
        .find(|(_, s)| *s == slot)
        .map_or("?", |(k, _)| k)
}

/// The look a query names. Unknown keys are ignored; bad numbers, an unknown race or slot are refused.
pub fn parse_look(query: &str) -> Result<Look, String> {
    let mut look = Look::default();
    let mut race = None;
    let num = |k: &str, v: &str, max: u32| -> Result<u32, String> {
        v.parse::<u32>()
            .ok()
            .filter(|n| *n <= max)
            .ok_or_else(|| format!("bad {k}"))
    };
    for (k, v) in url::form_urlencoded::parse(query.as_bytes()) {
        match k.as_ref() {
            "race" => race = Some(num("race", &v, 255)?),
            "female" => look.female = num("female", &v, 1)? == 1,
            "skin" => look.skin = num("skin", &v, 255)?,
            "face" => look.face = num("face", &v, 255)?,
            "hair" => look.hair_style = num("hair", &v, 255)?,
            "haircolor" => look.hair_color = num("haircolor", &v, 255)?,
            "facial" => look.facial_style = num("facial", &v, 255)?,
            "items" => {
                // `slot:display` or `slot:display:enchant` (SpellItemEnchantment id; weapon slots only draw it)
                for pair in v.split(',').filter(|p| !p.is_empty()) {
                    let mut it = pair.split(':');
                    let (s, d) = (it.next().unwrap_or(""), it.next().ok_or("bad item")?);
                    let e = it.next();
                    if it.next().is_some() {
                        return Err("bad item".into());
                    }
                    let slot = SLOTS
                        .iter()
                        .find(|(k, _)| *k == s)
                        .map(|(_, s)| *s)
                        .ok_or("bad slot")?;
                    let display = num("displayId", d, 10_000_000)?;
                    let enchant = e.map_or(Ok(0), |e| num("enchantId", e, 10_000_000))?;
                    look.items.retain(|(x, _)| *x != slot);
                    look.enchants.retain(|(x, _)| *x != slot);
                    if display > 0 {
                        look.items.push((slot, display));
                        if enchant > 0 && matches!(slot, Slot::MainHand | Slot::OffHand) {
                            look.enchants.push((slot, enchant));
                        }
                    }
                }
            }
            _ => {}
        }
    }
    look.race = race.ok_or("race missing")?;
    dress::race_files(look.race).ok_or("unknown race")?;
    look.items
        .sort_by_key(|(s, _)| SLOTS.iter().position(|(_, x)| x == s));
    look.enchants
        .sort_by_key(|(s, _)| SLOTS.iter().position(|(_, x)| x == s));
    Ok(look)
}

/// One string per distinct look (items in canonical order).
pub fn look_key(l: &Look) -> String {
    let items: Vec<String> = l
        .items
        .iter()
        .map(|(s, d)| match l.enchants.iter().find(|(x, _)| x == s) {
            Some((_, e)) => format!("{}:{d}:{e}", slot_key(*s)),
            None => format!("{}:{d}", slot_key(*s)),
        })
        .collect();
    format!(
        "r{}f{}s{}fa{}h{}hc{}fs{}|{}",
        l.race,
        u8::from(l.female),
        l.skin,
        l.face,
        l.hair_style,
        l.hair_color,
        l.facial_style,
        items.join(",")
    )
}

/// FNV-1a 64: a stable file name for a cache key (std's hasher may change between Rust releases).
pub fn fnv64(s: &str) -> u64 {
    s.bytes().fold(0xcbf2_9ce4_8422_2325, |h, b| {
        (h ^ u64::from(b)).wrapping_mul(0x0100_0000_01b3)
    })
}

/// Memory LRU (front = most recent) + the disk cache folder.
pub struct Cache {
    dir: PathBuf,
    mem: Mutex<VecDeque<(String, Arc<Vec<u8>>)>>,
}

impl Cache {
    pub fn new(dir: PathBuf) -> Cache {
        Cache {
            dir,
            mem: Mutex::new(VecDeque::new()),
        }
    }

    fn file(&self, key: &str) -> PathBuf {
        self.dir.join(format!("{:016x}.glb", fnv64(key)))
    }

    pub fn get(&self, key: &str) -> Option<Arc<Vec<u8>>> {
        let mut mem = self.mem.lock().expect("model cache lock");
        if let Some(i) = mem.iter().position(|(k, _)| k == key) {
            let hit = mem.remove(i).expect("index in range");
            let bytes = hit.1.clone();
            mem.push_front(hit);
            return Some(bytes);
        }
        drop(mem);
        let bytes = std::fs::read(self.file(key))
            .ok()
            .filter(|b| b.starts_with(b"glTF"))?;
        let bytes = Arc::new(bytes);
        self.remember(key, bytes.clone());
        Some(bytes)
    }

    fn remember(&self, key: &str, bytes: Arc<Vec<u8>>) {
        let mut mem = self.mem.lock().expect("model cache lock");
        mem.retain(|(k, _)| k != key);
        mem.push_front((key.to_string(), bytes));
        mem.truncate(MEM_CAP);
    }

    pub fn put(&self, key: &str, bytes: Vec<u8>) -> Arc<Vec<u8>> {
        let bytes = Arc::new(bytes);
        self.remember(key, bytes.clone());
        if let Err(e) = self.write_disk(key, &bytes) {
            tracing::warn!(error = %e, "model cache: could not write the GLB to disk");
        }
        bytes
    }

    fn write_disk(&self, key: &str, bytes: &[u8]) -> std::io::Result<()> {
        std::fs::create_dir_all(&self.dir)?;
        let path = self.file(key);
        let tmp = path.with_extension("tmp");
        std::fs::write(&tmp, bytes)?;
        std::fs::rename(&tmp, &path)?;
        prune(&self.dir, DISK_CAP);
        Ok(())
    }

    /// Forget everything (another client folder).
    pub fn clear_memory(&self) {
        self.mem.lock().expect("model cache lock").clear();
    }
}

/// Keep the `keep` newest `.glb` files of `dir`.
fn prune(dir: &Path, keep: usize) {
    let Ok(rd) = std::fs::read_dir(dir) else {
        return;
    };
    let mut files: Vec<(std::time::SystemTime, PathBuf)> = rd
        .filter_map(Result::ok)
        .map(|e| e.path())
        .filter(|p| p.extension().is_some_and(|x| x == "glb"))
        .filter_map(|p| Some((std::fs::metadata(&p).ok()?.modified().ok()?, p)))
        .collect();
    if files.len() <= keep {
        return;
    }
    files.sort_by_key(|f| std::cmp::Reverse(f.0));
    for (_, p) in files.into_iter().skip(keep) {
        let _ = std::fs::remove_file(p);
    }
}

#[derive(Debug, Clone, PartialEq)]
enum Load {
    Idle,
    Loading,
    Ready,
    Error(String),
}

struct Info {
    load: Load,
    /// The client folder being / last loaded.
    source: Option<PathBuf>,
    elapsed_ms: u64,
}

struct Client {
    files: ClientFiles,
    tables: Tables,
    /// Talent Builder trees of the 9 classes (built on first use)
    talents: Option<Arc<Vec<Value>>>,
    /// SpellIcon id -> texture path (loaded on first use)
    spell_icons: Option<HashMap<u32, String>>,
}

pub struct ModelState {
    info: Mutex<Info>,
    client: Mutex<Option<Client>>,
    pub cache: Cache,
}

impl ModelState {
    pub fn new(local_dir: &Path) -> ModelState {
        ModelState {
            info: Mutex::new(Info {
                load: Load::Idle,
                source: None,
                elapsed_ms: 0,
            }),
            client: Mutex::new(None),
            cache: Cache::new(local_dir.join("model-cache")),
        }
    }
}

/// Start opening the client (no-op while loading or once ready for the same folder). The profile changed since:
/// the old one is dropped first.
fn start(app: &AppHandle, source: &Path) {
    let st = app.state::<ModelState>();
    {
        let mut info = st.info.lock().expect("model info lock");
        if info.source.as_deref() == Some(source)
            && matches!(info.load, Load::Loading | Load::Ready)
        {
            return;
        }
        info.load = Load::Loading;
        info.source = Some(source.to_path_buf());
    }
    *st.client.lock().expect("model client lock") = None;
    st.cache.clear_memory();
    let (app2, client) = (app.clone(), source.to_path_buf());
    std::thread::spawn(move || {
        let t = Instant::now();
        let r = ClientFiles::open(&client).and_then(|mut files| {
            Tables::load(&mut files).map(|tables| Client {
                files,
                tables,
                talents: None,
                spell_icons: None,
            })
        });
        let st = app2.state::<ModelState>();
        let ms = t.elapsed().as_millis() as u64;
        let load = match r {
            Ok(c) => {
                tracing::info!(archives = c.files.archives().len() as u64, ms, client = %client.display(), "3D models: client opened");
                *st.client.lock().expect("model client lock") = Some(c);
                Load::Ready
            }
            Err(e) => {
                tracing::warn!(error = %e, client = %client.display(), "3D models: client could not be opened");
                Load::Error(e.to_string())
            }
        };
        let mut info = st.info.lock().expect("model info lock");
        if info.source.as_deref() == Some(client.as_path()) {
            info.load = load;
            info.elapsed_ms = ms;
        }
    });
}

fn status_value(app: &AppHandle) -> Value {
    let st = app.state::<ModelState>();
    let current = crate::art::source_profile(app);
    let info = st.info.lock().expect("model info lock");
    let same = current.is_some() && info.source == current;
    let (state, error) = match (&current, same, &info.load) {
        (None, _, _) => ("noclient", None),
        (Some(_), false, _) | (_, _, Load::Idle) => ("idle", None),
        (_, _, Load::Loading) => ("loading", None),
        (_, _, Load::Ready) => ("ready", None),
        (_, _, Load::Error(e)) => ("error", Some(e.clone())),
    };
    json!({
        "state": state,
        "error": error,
        "source": current.map(|p| p.display().to_string()),
        "elapsedMs": info.elapsed_ms,
        "baseUrl": format!("http://{SCHEME}.localhost/"),
    })
}

/// The 3D model service's state; `start: true` opens the client when it is not open (or open for another folder).
#[tauri::command]
pub fn model_status(app: AppHandle, start: Option<bool>) -> Value {
    if start == Some(true)
        && let Some(src) = crate::art::source_profile(&app)
    {
        let st = app.state::<ModelState>();
        let stale = {
            let info = st.info.lock().expect("model info lock");
            info.source.as_deref() != Some(src.as_path())
                || matches!(info.load, Load::Idle | Load::Error(_))
        };
        if stale {
            self::start(&app, &src);
        }
    }
    status_value(&app)
}

/// Origins the UI runs on (release `http://tauri.localhost`, dev server); the GLB is fetched cross-origin.
pub fn allowed_origin(origin: Option<&str>) -> &'static str {
    const OK: [&str; 4] = [
        "http://tauri.localhost",
        "tauri://localhost",
        "http://127.0.0.1:1422",
        "http://localhost:1422",
    ];
    origin
        .and_then(|o| OK.iter().find(|x| **x == o).copied())
        .unwrap_or(OK[0])
}

fn text(code: StatusCode, origin: &'static str, msg: &str) -> Response<Vec<u8>> {
    Response::builder()
        .status(code)
        .header(header::CONTENT_TYPE, "text/plain; charset=utf-8")
        .header(header::ACCESS_CONTROL_ALLOW_ORIGIN, origin)
        .header("X-Content-Type-Options", "nosniff")
        .body(msg.as_bytes().to_vec())
        .expect("response")
}

fn glb(origin: &'static str, bytes: &[u8]) -> Response<Vec<u8>> {
    body(origin, "model/gltf-binary", bytes)
}

fn body(origin: &'static str, kind: &str, bytes: &[u8]) -> Response<Vec<u8>> {
    Response::builder()
        .status(StatusCode::OK)
        .header(header::CONTENT_TYPE, kind)
        .header(header::CONTENT_LENGTH, bytes.len())
        .header(header::CACHE_CONTROL, "no-store")
        .header(header::ACCESS_CONTROL_ALLOW_ORIGIN, origin)
        .header("X-Content-Type-Options", "nosniff")
        .body(bytes.to_vec())
        .expect("response")
}

/// `/icon/<displayId>.png`: the item icon of an ItemDisplayInfo row, from the player's client.
pub fn request_icon(path: &str) -> Option<u32> {
    path.strip_prefix("/icon/")?
        .strip_suffix(".png")?
        .parse()
        .ok()
        .filter(|&d| d > 0)
}

fn respond_icon(app: &AppHandle, origin: &'static str, display: u32) -> Response<Vec<u8>> {
    let Some(source) = crate::art::source_profile(app) else {
        return text(StatusCode::SERVICE_UNAVAILABLE, origin, "no client folder");
    };
    let st = app.state::<ModelState>();
    let key = format!("icon|{}|{display}", source.display());
    if let Some(b) = st.cache.get(&key) {
        return body(origin, "image/png", &b);
    }
    let mut client = st.client.lock().expect("model client lock");
    let ready =
        st.info.lock().expect("model info lock").source.as_deref() == Some(source.as_path());
    let Some(c) = client.as_mut().filter(|_| ready) else {
        return text(
            StatusCode::SERVICE_UNAVAILABLE,
            origin,
            "client not open yet",
        );
    };
    let Some(icon) = c
        .tables
        .display
        .get(&display)
        .map(|d| d.icon.clone())
        .filter(|i| !i.is_empty())
    else {
        return text(StatusCode::NOT_FOUND, origin, "no icon");
    };
    match c.files.texture(&format!("Interface/Icons/{icon}.blp")) {
        Ok(img) => {
            let b = st.cache.put(&key, bb_model::glb::png_bytes(&img));
            body(origin, "image/png", &b)
        }
        Err(e) => text(StatusCode::NOT_FOUND, origin, &e.to_string()),
    }
}

/// `/spellicon/<id>.png`: a SpellIcon.dbc icon (talents, spells), from the player's client.
pub fn request_spell_icon(path: &str) -> Option<u32> {
    path.strip_prefix("/spellicon/")?
        .strip_suffix(".png")?
        .parse()
        .ok()
        .filter(|&d| d > 0)
}

fn respond_spell_icon(app: &AppHandle, origin: &'static str, id: u32) -> Response<Vec<u8>> {
    let Some(source) = crate::art::source_profile(app) else {
        return text(StatusCode::SERVICE_UNAVAILABLE, origin, "no client folder");
    };
    let st = app.state::<ModelState>();
    let key = format!("spellicon|{}|{id}", source.display());
    if let Some(b) = st.cache.get(&key) {
        return body(origin, "image/png", &b);
    }
    let mut client = st.client.lock().expect("model client lock");
    let ready =
        st.info.lock().expect("model info lock").source.as_deref() == Some(source.as_path());
    let Some(c) = client.as_mut().filter(|_| ready) else {
        return text(
            StatusCode::SERVICE_UNAVAILABLE,
            origin,
            "client not open yet",
        );
    };
    if c.spell_icons.is_none() {
        match c.files.dbc("SpellIcon") {
            Ok(d) => c.spell_icons = Some(bb_model::talents::spell_icons(&d)),
            Err(e) => return text(StatusCode::NOT_FOUND, origin, &e.to_string()),
        }
    }
    let Some(path) = c
        .spell_icons
        .as_ref()
        .and_then(|m| m.get(&id))
        .filter(|p| !p.is_empty())
        .cloned()
    else {
        return text(StatusCode::NOT_FOUND, origin, "no icon");
    };
    match c.files.texture(&format!("{path}.blp")) {
        Ok(img) => {
            let b = st.cache.put(&key, bb_model::glb::png_bytes(&img));
            body(origin, "image/png", &b)
        }
        Err(e) => text(StatusCode::NOT_FOUND, origin, &e.to_string()),
    }
}

fn talent_reply(state: &Value, error: &Value, tree: Value, base: &Value) -> Value {
    json!({ "state": state, "error": error, "tree": tree, "baseUrl": base })
}

/// The trees of one class from the open client, or the model service's state while it is not open yet:
/// `{ state: "ready", tree: {...}, baseUrl }` / `{ state: "loading" | "idle" | "noclient" | "error", error }`.
fn talents_for(app: &AppHandle, class_id: u8) -> Result<Value, String> {
    if !bb_model::talents::CLASSES.iter().any(|c| c.0 == class_id) {
        return Err(format!("unknown class {class_id}"));
    }
    let status = model_status(app.clone(), Some(true));
    let base = &status["baseUrl"];
    if status["state"] != "ready" {
        return Ok(talent_reply(
            &status["state"],
            &status["error"],
            Value::Null,
            base,
        ));
    }
    let st = app.state::<ModelState>();
    let mut client = st.client.lock().expect("model client lock");
    let Some(c) = client.as_mut() else {
        return Ok(talent_reply(
            &json!("loading"),
            &Value::Null,
            Value::Null,
            base,
        ));
    };
    if c.talents.is_none() {
        let t = Instant::now();
        match bb_model::talents::load(&mut c.files) {
            Ok(classes) => {
                let sources: Vec<&str> = classes.iter().map(|c| c.source.as_str()).collect();
                tracing::info!(ms = t.elapsed().as_millis() as u64, sources = ?sources, "talent trees built");
                let values = classes
                    .iter()
                    .map(|c| serde_json::to_value(c).expect("talent trees serialise"))
                    .collect();
                c.talents = Some(Arc::new(values));
            }
            Err(e) => {
                tracing::warn!(error = %e, "talent trees could not be read");
                return Ok(talent_reply(
                    &json!("error"),
                    &json!(e.to_string()),
                    Value::Null,
                    base,
                ));
            }
        }
    }
    let tree = c
        .talents
        .as_ref()
        .and_then(|all| all.iter().find(|t| t["classId"] == class_id).cloned())
        .unwrap_or(Value::Null);
    Ok(talent_reply(&json!("ready"), &Value::Null, tree, base))
}

/// Talent Builder data of one class (`classId` 1-11, the 9 realm classes), read from the player's own client.
#[tauri::command]
pub async fn talent_data(app: AppHandle, class_id: u8) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || talents_for(&app, class_id))
        .await
        .map_err(|e| e.to_string())?
}

/// The look a request names, or the error status and text (only `/look.glb?...`).
pub fn request_look(path: &str, query: Option<&str>) -> Result<Look, (StatusCode, String)> {
    if path != "/look.glb" {
        return Err((StatusCode::NOT_FOUND, "not found".into()));
    }
    parse_look(query.unwrap_or("")).map_err(|e| (StatusCode::BAD_REQUEST, e))
}

fn respond(app: &AppHandle, req: &Request<Vec<u8>>) -> Response<Vec<u8>> {
    let origin = allowed_origin(
        req.headers()
            .get(header::ORIGIN)
            .and_then(|v| v.to_str().ok()),
    );
    if let Some(display) = request_icon(req.uri().path()) {
        return respond_icon(app, origin, display);
    }
    if let Some(id) = request_spell_icon(req.uri().path()) {
        return respond_spell_icon(app, origin, id);
    }
    let look = match request_look(req.uri().path(), req.uri().query()) {
        Ok(l) => l,
        Err((code, msg)) => return text(code, origin, &msg),
    };
    let Some(source) = crate::art::source_profile(app) else {
        return text(StatusCode::SERVICE_UNAVAILABLE, origin, "no client folder");
    };
    let st = app.state::<ModelState>();
    let key = format!("{RECIPE}|{}|{}", source.display(), look_key(&look));
    if let Some(b) = st.cache.get(&key) {
        return glb(origin, &b);
    }
    let mut client = st.client.lock().expect("model client lock");
    let ready =
        st.info.lock().expect("model info lock").source.as_deref() == Some(source.as_path());
    let Some(c) = client.as_mut().filter(|_| ready) else {
        return text(
            StatusCode::SERVICE_UNAVAILABLE,
            origin,
            "client not open yet",
        );
    };
    let t = Instant::now();
    match dress::glb_animated(&mut c.files, &c.tables, &look) {
        Ok(bytes) => {
            tracing::info!(look = %look_key(&look), bytes = bytes.len() as u64, ms = t.elapsed().as_millis() as u64, "3D model built");
            let b = st.cache.put(&key, bytes);
            glb(origin, &b)
        }
        Err(e) => {
            tracing::warn!(look = %look_key(&look), error = %e, "3D model failed");
            text(StatusCode::INTERNAL_SERVER_ERROR, origin, &e.to_string())
        }
    }
}

/// Asynchronous scheme handler: building a look reads the client (tens of ms to seconds), off the webview thread.
pub fn protocol(app: &AppHandle, req: Request<Vec<u8>>, responder: UriSchemeResponder) {
    let app = app.clone();
    std::thread::spawn(move || responder.respond(respond(&app, &req)));
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_a_look_and_keys_it_canonically() {
        let l = parse_look("race=3&female=1&skin=2&face=5&hair=7&haircolor=2&facial=4&items=chest:27266,head:17805,mainhand:23543").unwrap();
        assert_eq!(
            (
                l.race,
                l.female,
                l.skin,
                l.face,
                l.hair_style,
                l.hair_color,
                l.facial_style
            ),
            (3, true, 2, 5, 7, 2, 4)
        );
        assert_eq!(
            l.items,
            [
                (Slot::Head, 17805),
                (Slot::Chest, 27266),
                (Slot::MainHand, 23543)
            ]
        );
        let same = parse_look("items=head:17805,mainhand:23543,chest:27266&facial=4&haircolor=2&hair=7&face=5&skin=2&female=1&race=3&x=1").unwrap();
        assert_eq!(
            look_key(&l),
            look_key(&same),
            "order of params and items does not matter"
        );
        assert_eq!(
            look_key(&l),
            "r3f1s2fa5h7hc2fs4|head:17805,chest:27266,mainhand:23543"
        );
        let enc = parse_look("race=1&items=head%3A5%2Cfeet%3A6").unwrap();
        assert_eq!(
            enc.items,
            [(Slot::Head, 5), (Slot::Feet, 6)],
            "url-encoded list"
        );
        let dup = parse_look("race=1&items=head:5,head:9,feet:0").unwrap();
        assert_eq!(dup.items, [(Slot::Head, 9)], "last wins, 0 = empty");
    }

    #[test]
    fn weapons_carry_an_enchant() {
        let l = parse_look("race=1&items=offhand:7:803,mainhand:23543:1900,chest:5:1891,head:6")
            .unwrap();
        assert_eq!(
            l.items,
            [
                (Slot::Head, 6),
                (Slot::Chest, 5),
                (Slot::MainHand, 23543),
                (Slot::OffHand, 7)
            ]
        );
        assert_eq!(
            l.enchants,
            [(Slot::MainHand, 1900), (Slot::OffHand, 803)],
            "only weapon slots keep an enchant"
        );
        assert_eq!(
            look_key(&l),
            "r1f0s0fa0h0hc0fs0|head:6,chest:5,mainhand:23543:1900,offhand:7:803"
        );
        let enc = parse_look("race=1&items=mainhand%3A23543%3A1900").unwrap();
        assert_eq!(enc.enchants, [(Slot::MainHand, 1900)], "url-encoded colons");
        let plain = parse_look("race=1&items=mainhand:23543:0").unwrap();
        assert!(plain.enchants.is_empty(), "0 = no enchant");
        assert_eq!(
            look_key(&plain),
            "r1f0s0fa0h0hc0fs0|mainhand:23543",
            "same key as the 2-part form"
        );
        let re = parse_look("race=1&items=mainhand:5:1900,mainhand:6").unwrap();
        assert!(
            re.enchants.is_empty(),
            "a later entry for the slot drops the old enchant"
        );
        let gone = parse_look("race=1&items=mainhand:0:1900").unwrap();
        assert!(
            gone.items.is_empty() && gone.enchants.is_empty(),
            "no weapon, no enchant"
        );
        for bad in [
            "race=1&items=mainhand:5:x",
            "race=1&items=mainhand:5:1:2",
            "race=1&items=mainhand:5:-1",
            "race=1&items=mainhand:5:99999999",
        ] {
            assert!(parse_look(bad).is_err(), "{bad}");
        }
    }

    #[test]
    fn refuses_bad_looks() {
        for bad in [
            "",
            "female=1",
            "race=9",
            "race=99",
            "race=1&skin=-1",
            "race=1&skin=256",
            "race=1&female=2",
            "race=1&items=finger:5",
            "race=1&items=head",
            "race=1&items=head:x",
            "race=1&items=head:99999999",
        ] {
            assert!(parse_look(bad).is_err(), "{bad}");
        }
        assert_eq!(
            request_look("/x.glb", Some("race=1")).unwrap_err().0,
            StatusCode::NOT_FOUND
        );
        assert_eq!(
            request_look("/../look.glb", Some("race=1")).unwrap_err().0,
            StatusCode::NOT_FOUND
        );
        assert!(request_look("/look.glb", Some("race=1")).is_ok());
        assert_eq!(request_icon("/icon/7083.png"), Some(7083));
        assert_eq!(request_icon("/icon/0.png"), None);
        assert_eq!(request_icon("/icon/../x.png"), None);
        assert_eq!(request_icon("/icon/12.blp"), None);
        assert_eq!(request_spell_icon("/spellicon/1462.png"), Some(1462));
        assert_eq!(request_spell_icon("/spellicon/0.png"), None);
        assert_eq!(request_spell_icon("/spellicon/../1.png"), None);
        assert_eq!(request_spell_icon("/icon/1462.png"), None);
        assert_eq!(request_icon("/spellicon/1462.png"), None);
        assert_eq!(
            request_look("/look.glb", Some("race=0")).unwrap_err().0,
            StatusCode::BAD_REQUEST
        );
        assert_eq!(
            request_look("/look.glb", None).unwrap_err().0,
            StatusCode::BAD_REQUEST
        );
    }

    #[test]
    fn cors_only_for_the_app_origins() {
        assert_eq!(
            allowed_origin(Some("http://tauri.localhost")),
            "http://tauri.localhost"
        );
        assert_eq!(
            allowed_origin(Some("http://127.0.0.1:1422")),
            "http://127.0.0.1:1422"
        );
        assert_eq!(
            allowed_origin(Some("https://evil.example")),
            "http://tauri.localhost"
        );
    }

    #[test]
    fn fnv_is_stable() {
        assert_eq!(fnv64(""), 0xcbf2_9ce4_8422_2325);
        assert_eq!(fnv64("a"), 0xaf63_dc4c_8601_ec8c);
    }

    #[test]
    fn cache_is_an_lru_backed_by_the_disk_folder() {
        let d = tempfile::tempdir().unwrap();
        let dir = d.path().join("model-cache");
        let c = Cache::new(dir.clone());
        let glb = |n: u8| [b"glTF".as_slice(), &[n]].concat();
        for i in 0..(MEM_CAP + 2) {
            c.put(&format!("k{i}"), glb(i as u8));
        }
        assert_eq!(c.mem.lock().unwrap().len(), MEM_CAP);
        assert!(
            c.mem.lock().unwrap().iter().all(|(k, _)| k != "k0"),
            "oldest evicted from memory"
        );
        assert_eq!(c.get("k0").unwrap()[4], 0, "still on disk");
        assert_eq!(
            c.mem.lock().unwrap().front().unwrap().0,
            "k0",
            "a hit moves to the front"
        );
        assert_eq!(
            std::fs::read_dir(&dir).unwrap().count(),
            MEM_CAP + 2,
            "files only in model-cache, no temp left"
        );
        std::fs::write(c.file("bad"), b"nope").unwrap();
        assert!(c.get("bad").is_none(), "a non-GLB file is not served");
        assert!(c.get("missing").is_none());
    }

    #[test]
    fn prune_keeps_the_newest() {
        let d = tempfile::tempdir().unwrap();
        for i in 0..5 {
            let p = d.path().join(format!("{i}.glb"));
            std::fs::write(&p, b"glTF").unwrap();
            let t =
                std::time::SystemTime::UNIX_EPOCH + std::time::Duration::from_secs(1_000_000 + i);
            std::fs::File::options()
                .write(true)
                .open(&p)
                .unwrap()
                .set_modified(t)
                .unwrap();
        }
        std::fs::write(d.path().join("keep.txt"), b"x").unwrap();
        prune(d.path(), 2);
        let mut left: Vec<String> = std::fs::read_dir(d.path())
            .unwrap()
            .map(|e| e.unwrap().file_name().into_string().unwrap())
            .collect();
        left.sort();
        assert_eq!(left, ["3.glb", "4.glb", "keep.txt"]);
    }
}
