//! `bb-launch`: headless driver for the launcher engine (the same `bb-client` code the Tauri app
//! runs). Used for the owner-PC live checks (P16.3 live install, P16.4 T-* tests) and support.
//! The trust store / manifest cache default to `%LOCALAPPDATA%\Bronzebeard\bb-launch\`, separate
//! from the app's. The feed token comes from an environment variable, never argv.

use std::path::{Path, PathBuf};
use std::sync::Arc;
use std::sync::atomic::Ordering;
use std::time::Instant;

use bb_client::service::{self, Engine, FeedConfig, LaunchOptions, ProfileSpec, Release, Transfer};
use bb_update::plan::PlanMode;
use clap::{Parser, Subcommand};

#[derive(Parser)]
#[command(name = "bb-launch", version, about = "Atherion launcher engine driver")]
struct Cli {
    /// Trust store + manifest cache directory.
    #[arg(long, global = true)]
    config_dir: Option<PathBuf>,
    #[command(subcommand)]
    cmd: Cmd,
}

#[derive(clap::Args, Clone)]
struct FeedArgs {
    /// Feed root, e.g. http://127.0.0.1:8380/
    #[arg(long)]
    feed: String,
    /// Environment variable holding the device token.
    #[arg(long, default_value = "BB_FEED_TOKEN")]
    token_env: String,
    #[arg(long, default_value = "stable")]
    channel: String,
    #[arg(long)]
    pinned: Option<String>,
    /// `feedCaPin`: SHA-256 hex of the certificate the https feed must present (`server/feed/ca-pin.ps1`).
    #[arg(long)]
    ca_pin: Option<String>,
}

#[derive(clap::Args, Clone)]
struct ProfileArgs {
    /// Profile folder.
    #[arg(long)]
    root: PathBuf,
    /// `pristine` (Standard) or `hd` (Ultra-HD).
    #[arg(long, default_value = "pristine")]
    profile: String,
    /// Read-only adoption source (repeatable).
    #[arg(long)]
    seed: Vec<PathBuf>,
    /// Sibling profile for hard-link reuse (repeatable).
    #[arg(long)]
    sibling: Vec<PathBuf>,
    #[arg(long)]
    no_hardlinks: bool,
    #[arg(long)]
    d3d9_off: bool,
    #[arg(long)]
    dxgi_off: bool,
}

#[derive(Subcommand)]
enum Cmd {
    /// Validate a folder (purpose: new | in-place | source).
    Probe {
        folder: PathBuf,
        #[arg(long, default_value = "new")]
        purpose: String,
    },
    /// Update / install / adopt (with --seed) / repair a profile from the feed.
    Install {
        #[command(flatten)]
        feed: FeedArgs,
        #[command(flatten)]
        p: ProfileArgs,
        #[arg(long, default_value_t = 4)]
        parallel: usize,
        #[arg(long, default_value_t = 0)]
        bandwidth_kbps: u32,
        #[arg(long)]
        repair: bool,
        /// Only plan (what would be downloaded / seeded).
        #[arg(long)]
        dry_run: bool,
        #[arg(long)]
        json: Option<PathBuf>,
    },
    /// Install / update the launcher-art layer (D-036: hero loops) from <feed>/launcher-art/ into --dir
    /// (the app uses %LOCALAPPDATA%\Bronzebeard\Launcher\launcher-art). --channel/--pinned are ignored (stable).
    LauncherArt {
        #[command(flatten)]
        feed: FeedArgs,
        #[arg(long)]
        dir: PathBuf,
        /// Launcher version to check minimumLauncherVersion against.
        #[arg(long, default_value = env!("CARGO_PKG_VERSION"))]
        launcher_version: String,
    },
    /// Build the launcher client-art cache (D-032) from a client folder, read-only (mpqcli).
    ClientArt {
        #[arg(long)]
        client: PathBuf,
        #[arg(long)]
        out: PathBuf,
        #[arg(long)]
        mpqcli: Option<PathBuf>,
        /// Another list in the client-art.list format instead of the compiled-in one (e.g. the shop icons a mock
        /// catalog shows: ui-v3 dev art).
        #[arg(long)]
        list: Option<PathBuf>,
    },
    /// Read-only verify + foreign MPQ scan of a profile (release from the profile).
    Verify {
        #[command(flatten)]
        p: ProfileArgs,
        #[arg(long)]
        mpqcli: Option<PathBuf>,
        #[arg(long)]
        json: Option<PathBuf>,
    },
    /// Play sequence + launch; waits for exit (or kills after --kill-after seconds).
    Play {
        #[command(flatten)]
        p: ProfileArgs,
        #[arg(long, default_value = "127.0.0.1")]
        realm: String,
        #[arg(long)]
        no_hd_patches: bool,
        #[arg(long)]
        clear_cache: bool,
        #[arg(long)]
        kill_after: Option<u64>,
        /// Write the pid here as soon as the game started.
        #[arg(long)]
        pid_file: Option<PathBuf>,
        /// Game executable override: `Ascension.exe` or `Atherion.exe` (D-042). Omitted = the installed
        /// release's `gameExe`, else Ascension.exe.
        #[arg(long, value_parser = parse_game_exe)]
        game_exe: Option<bb_manifest::GameExe>,
        /// P21 automatic login as the app does it: sign in to bb-api with BBL_ACCOUNT / BBL_PW from the environment
        /// (never printed, never on the command line), fetch a one-time launch ticket, hand it to the client through
        /// Config.wtf, then scrub the line once the glue has loaded (or the game exits / 60 s pass) and sign out.
        #[arg(long)]
        auto_login: bool,
        /// bb-api base URL for --auto-login.
        #[arg(long, default_value = "http://127.0.0.1:8095")]
        api: String,
        /// With --auto-login: the glue also enters the world with the last character (`:E`). Default: stop at the
        /// character list.
        #[arg(long)]
        enter_world: bool,
    },
    /// SHA-256 of every file below a folder (parallel), as JSON {path: sha256}.
    HashTree {
        dir: PathBuf,
        #[arg(long)]
        out: PathBuf,
    },
    /// Compare two hash-tree JSON files: changed / added / removed.
    DiffTree { before: PathBuf, after: PathBuf },
    /// Files of a seed folder that the release does not contain.
    SeedExtras {
        #[command(flatten)]
        feed: FeedArgs,
        seed: PathBuf,
    },
    /// Realm reachability probe (auth 3724 + world 8085).
    Realm { host: String },
}

/// `play --auto-login`: sign in with BBL_ACCOUNT / BBL_PW (environment only; the password is wiped by
/// `bb_api_client::Password` once the request is built) and fetch a one-time launch ticket. Prints the account and
/// expiry, never the ticket or the password.
async fn cli_launch_ticket(
    api: &str,
    enter_world: bool,
) -> (bb_api_client::ApiClient, bb_client::autologin::TicketLaunch) {
    let account = std::env::var("BBL_ACCOUNT").unwrap_or_default();
    let pw = std::env::var("BBL_PW").unwrap_or_default();
    if account.is_empty() || pw.is_empty() {
        die("--auto-login needs BBL_ACCOUNT and BBL_PW in the environment");
    }
    let device_id = uuid::Uuid::new_v4().simple().to_string();
    let c = bb_api_client::ApiClient::new(api).unwrap_or_else(|e| die(e.code));
    let login = c
        .login(
            &account,
            bb_api_client::Password::new(pw),
            &device_id,
            "bb-launch CLI",
        )
        .await
        .unwrap_or_else(|e| die(format!("bb-api login failed: {}", e.code)));
    println!("  ok   signin     {} (bb-api {api})", login.account.name);
    let c = c.with_bearer(login.session.token.clone());
    let t = c
        .launch_ticket(None)
        .await
        .unwrap_or_else(|e| die(format!("launch ticket refused: {}", e.code)));
    if !bb_client::autologin::valid_account(&t.account) {
        die("launch ticket refused: unexpected account name");
    }
    println!(
        "  ok   ticket     one-time ticket for {} on realm {} ({}), expires {} (value not printed)",
        t.account, t.realm_id, t.realm_name, t.expires_at
    );
    (
        c,
        bb_client::autologin::TicketLaunch::new(&t.account, t.secret(), enter_world),
    )
}

fn parse_game_exe(s: &str) -> Result<bb_manifest::GameExe, String> {
    bb_manifest::GameExe::parse(s)
        .ok_or_else(|| format!("{s:?}: use Ascension.exe or Atherion.exe"))
}

fn die(e: impl std::fmt::Display) -> ! {
    eprintln!("bb-launch: {e}");
    std::process::exit(1)
}

fn config_dir(c: &Option<PathBuf>) -> PathBuf {
    c.clone().unwrap_or_else(|| {
        let base = std::env::var_os("LOCALAPPDATA")
            .map(PathBuf::from)
            .unwrap_or_else(|| PathBuf::from("."));
        base.join("Bronzebeard").join("bb-launch")
    })
}

fn feed_cfg(f: &FeedArgs) -> FeedConfig {
    if !service::feed_url_ok(&f.feed) {
        die(format!(
            "feed URL {} not allowed (https, or http on loopback/LAN)",
            f.feed
        ));
    }
    let mut url = url::Url::parse(&f.feed).unwrap_or_else(|e| die(e));
    if !url.path().ends_with('/') {
        url.set_path(&format!("{}/", url.path()));
    }
    FeedConfig {
        url,
        token: std::env::var(&f.token_env).ok().filter(|t| !t.is_empty()),
        channel: f.channel.clone(),
        pinned: f.pinned.clone(),
        ca_pin: f.ca_pin.clone(),
    }
}

fn profile(p: &ProfileArgs) -> ProfileSpec {
    let mut s = ProfileSpec::new(&p.profile, &p.root);
    s.seeds = p.seed.clone();
    s.siblings = p.sibling.clone();
    s.allow_hardlinks = !p.no_hardlinks;
    s.graphics.d3d9_off = p.d3d9_off;
    s.graphics.dxgi_off = p.dxgi_off;
    s
}

fn write_json<T: serde::Serialize>(p: &Option<PathBuf>, v: &T) {
    if let Some(p) = p {
        let b = serde_json::to_vec_pretty(v).expect("serialises");
        std::fs::write(p, b).unwrap_or_else(|e| die(format!("{}: {e}", p.display())));
    }
}

fn hash_tree(dir: &Path) -> std::collections::BTreeMap<String, String> {
    let mut rels = vec![];
    let mut paths = vec![];
    for e in walkdir::WalkDir::new(dir)
        .follow_links(false)
        .into_iter()
        .flatten()
    {
        if e.file_type().is_file() {
            let rel = e
                .path()
                .strip_prefix(dir)
                .expect("below")
                .to_string_lossy()
                .replace('\\', "/");
            if rel.starts_with(".bronzebeard/") {
                continue;
            }
            rels.push(rel);
            paths.push(e.path().to_path_buf());
        }
    }
    let hs = bb_update::fsx::sha256_files_parallel(&paths, bb_update::fsx::hash_threads());
    rels.into_iter()
        .zip(hs)
        .map(|(r, h)| (r, h.unwrap_or_else(|| "<unreadable>".into())))
        .collect()
}

#[tokio::main]
async fn main() {
    let cli = Cli::parse();
    let cfg = config_dir(&cli.config_dir);
    let engine = Engine::new(bb_client::keys::feed_keys(), &cfg);
    match cli.cmd {
        Cmd::Probe { folder, purpose } => {
            let pur = match purpose.as_str() {
                "new" => bb_client::folder::Purpose::NewProfile,
                "in-place" => bb_client::folder::Purpose::ManageInPlace,
                "source" => bb_client::folder::Purpose::AdoptSource,
                _ => die("purpose: new | in-place | source"),
            };
            let ctx = bb_client::folder::FolderCtx {
                launcher_dir: std::env::current_exe()
                    .ok()
                    .and_then(|p| p.parent().map(Path::to_path_buf)),
                baselines: bb_client::folder::default_baselines(),
                env: None,
            };
            let r = bb_client::folder::validate(&folder, pur, &ctx);
            println!("{}", serde_json::to_string_pretty(&r).expect("json"));
            if !r.ok {
                std::process::exit(1);
            }
        }
        Cmd::Install {
            feed,
            p,
            parallel,
            bandwidth_kbps,
            repair,
            dry_run,
            json,
        } => {
            let f = feed_cfg(&feed);
            let t0 = Instant::now();
            let rel = engine
                .fetch(&f)
                .await
                .unwrap_or_else(|e| die(format!("{}: {e}", e.code)));
            println!(
                "release {} ({} seq {}) {} files, {} bytes, verified with {}",
                rel.manifest.version,
                rel.manifest.channel,
                rel.manifest.sequence,
                rel.manifest.files.len(),
                rel.manifest.total_size(),
                bb_client::keys::feed_keys().len()
            );
            let spec = profile(&p);
            let mode = if repair {
                PlanMode::Repair
            } else {
                PlanMode::Update
            };
            if dry_run {
                let plan = service::check(&spec, &rel, mode)
                    .await
                    .unwrap_or_else(|e| die(format!("{}: {e}", e.code)));
                println!(
                    "plan: add {} replace {} delete {} keep {} | download {} objects {} bytes | seed {} files {} bytes | hard links {} | {} ms",
                    plan.add.len(),
                    plan.replace.len(),
                    plan.delete.len(),
                    plan.keep.len(),
                    plan.objects.len(),
                    plan.download_bytes,
                    plan.seed_files,
                    plan.seed_bytes,
                    plan.hard_links,
                    t0.elapsed().as_millis()
                );
                write_json(&json, &plan);
                return;
            }
            let last = Arc::new(std::sync::Mutex::new(Instant::now()));
            let tr = Transfer {
                parallel,
                progress: Some(Arc::new(move |pr: &bb_update::download::Progress| {
                    let mut l = last.lock().expect("lock");
                    if pr.phase != "downloading" || l.elapsed().as_secs() >= 2 {
                        *l = Instant::now();
                        eprintln!(
                            "  [{}] {}/{} files {}/{} bytes {:.1} MiB/s eta {:?}",
                            pr.phase,
                            pr.files_done,
                            pr.files_total,
                            pr.bytes_done,
                            pr.bytes_total,
                            pr.rate_bps / 1048576.0,
                            pr.eta_sec
                        );
                    }
                })),
                ..Default::default()
            };
            tr.bandwidth_kbps.store(bandwidth_kbps, Ordering::Relaxed);
            let r = service::run(&spec, &rel, mode, Some(&f), &tr)
                .await
                .unwrap_or_else(|e| die(format!("{}: {e}", e.code)));
            let d = r.download.clone().unwrap_or_default();
            println!(
                "{:?} {}: add {} replace {} delete {} keep {} | downloaded {} objects {} bytes in {} ms (parallel {}) | seeded {} files {} bytes | hard links {} | total {} ms",
                r.mode,
                r.version,
                r.plan.add.len(),
                r.plan.replace.len(),
                r.plan.delete.len(),
                r.plan.keep.len(),
                d.objects,
                d.bytes_received,
                d.elapsed_ms,
                parallel,
                r.plan.seed_files,
                r.plan.seed_bytes,
                r.plan.hard_links,
                t0.elapsed().as_millis()
            );
            write_json(&json, &r);
        }
        Cmd::LauncherArt {
            feed,
            dir,
            launcher_version,
        } => {
            let game = feed_cfg(&feed);
            let art = bb_client::artlayer::feed(&game).unwrap_or_else(|e| die(e));
            let eng = bb_client::artlayer::engine(bb_client::keys::feed_keys(), &cfg);
            let t = std::time::Instant::now();
            match bb_client::artlayer::sync(
                &eng,
                &art,
                &dir,
                &launcher_version,
                &Transfer::default(),
            )
            .await
            {
                Ok(Some((rel, r))) => {
                    println!(
                        "launcher-art {} ({}) from {}: {} files, {} added, {} replaced, {} deleted, {} bytes downloaded in {:.1} s -> {}",
                        rel.manifest.version,
                        rel.manifest.product,
                        art.url,
                        rel.manifest.files.len(),
                        r.plan.add.len(),
                        r.plan.replace.len(),
                        r.plan.delete.len(),
                        r.download.as_ref().map(|d| d.bytes_received).unwrap_or(0),
                        t.elapsed().as_secs_f64(),
                        dir.display()
                    );
                }
                Ok(None) => println!("launcher-art: the feed has no art release ({})", art.url),
                Err(e) => die(format!("{}: {}", e.code, e.message)),
            }
        }
        Cmd::ClientArt {
            client,
            out,
            mpqcli,
            list,
        } => {
            let exe = match mpqcli {
                Some(m) => m,
                None => bb_client::foreign::find_mpqcli(None)
                    .map(|m| m.exe)
                    .unwrap_or_else(|| {
                        eprintln!("mpqcli not found (pass --mpqcli or set BB_MPQCLI)");
                        std::process::exit(2)
                    }),
            };
            let text = match &list {
                Some(p) => std::fs::read_to_string(p).unwrap_or_else(|e| {
                    eprintln!("{}: {e}", p.display());
                    std::process::exit(2)
                }),
                None => bb_client::clientart::ART_LIST.to_string(),
            };
            let entries = bb_client::clientart::parse_list(&text).unwrap_or_else(|e| {
                eprintln!("{e}");
                std::process::exit(2)
            });
            let t = std::time::Instant::now();
            let src = bb_client::clientart::MpqCliSource { exe };
            match bb_client::clientart::extract(&client, &src, &entries, &out, &|d, n| {
                eprint!("\r{d}/{n}")
            }) {
                Ok(r) => {
                    eprintln!();
                    for (k, f) in &r.files {
                        println!(
                            "OK       {k}.png  {}x{}  <= {}:{}",
                            f.width, f.height, f.archive, f.source
                        );
                    }
                    for m in &r.missing {
                        println!("MISSING  {m}");
                    }
                    println!(
                        "{} written, {} missing -> {} in {:.1} s",
                        r.written,
                        r.missing.len(),
                        out.display(),
                        t.elapsed().as_secs_f64()
                    );
                    if !r.missing.is_empty() {
                        std::process::exit(1);
                    }
                }
                Err(e) => {
                    eprintln!("client-art failed: {e}");
                    std::process::exit(1);
                }
            }
        }
        Cmd::Verify { p, mpqcli, json } => {
            let spec = profile(&p);
            let rel = Release::from_profile(&spec.root, &engine.keys).unwrap_or_else(|e| die(e));
            let lister: Option<Arc<dyn bb_client::foreign::MpqLister>> = match mpqcli {
                Some(exe) => Some(Arc::new(bb_client::foreign::MpqCli { exe })),
                None => bb_client::foreign::find_mpqcli(None).map(|m| Arc::new(m) as _),
            };
            let r = service::verify(&spec, &rel, lister)
                .await
                .unwrap_or_else(|e| die(e));
            println!(
                "verify {}: {} files, missing {:?}, modified {:?}, kept {:?}, foreign {:?}, flagged {:?}, {} ms -> {}",
                r.version,
                r.files,
                r.missing,
                r.modified,
                r.kept,
                r.foreign
                    .archives
                    .iter()
                    .map(|a| &a.path)
                    .collect::<Vec<_>>(),
                r.foreign
                    .flagged()
                    .map(|a| (&a.path, a.dbc_entries.as_ref().map(|d| d.len())))
                    .collect::<Vec<_>>(),
                r.elapsed_ms,
                if r.ok { "OK" } else { "PROBLEMS" }
            );
            write_json(&json, &r);
        }
        Cmd::Play {
            p,
            realm,
            no_hd_patches,
            clear_cache,
            kill_after,
            pid_file,
            game_exe,
            auto_login,
            api,
            enter_world,
        } => {
            let spec = profile(&p);
            let (api_client, launch_ticket) = if auto_login {
                let (c, t) = cli_launch_ticket(&api, enter_world).await;
                (Some(c), Some(t))
            } else {
                (None, None)
            };
            let account_name = launch_ticket.as_ref().map(|t| t.account.clone());
            let spawned_at = std::time::SystemTime::now();
            let o = LaunchOptions {
                realm_host: realm,
                ascension_hd_patches: !no_hd_patches,
                clear_cache_on_launch: clear_cache,
                fix_config_realmlist: true,
                account_name,
                launch_ticket,
                extra_args: vec![],
                window_mode: "default".into(),
                resolution: String::new(),
                // non-Windows: through Wine; BB_WINE_RUNNER / BB_WINE_COMMAND / WINEPREFIX pick the runner
                wine: (!cfg!(windows)).then(cli_wine_settings),
                game_exe,
            };
            let (h, steps) = match service::play(&spec, &o) {
                Ok(x) => x,
                Err((steps, step, e)) => {
                    for s in steps {
                        println!("  ok   {:<10} {}", s.step, s.detail);
                    }
                    die(format!("step {step} failed: {}: {e}", e.code))
                }
            };
            for s in &steps {
                println!("  ok   {:<10} {}", s.step, s.detail);
            }
            if let Some(pf) = &pid_file {
                std::fs::write(pf, h.pid.to_string()).unwrap_or_else(|e| die(e));
            }
            let pid = h.pid;
            let waiter = std::thread::spawn(move || h.wait());
            if let Some(c) = api_client {
                // the app's scrubber: remove the ticket line once the glue loaded / the game exited / 60 s passed
                let root = spec.root.clone();
                let (reason, r) = tokio::task::spawn_blocking(move || {
                    bb_client::autologin::wait_and_scrub(
                        &root,
                        spawned_at,
                        bb_client::autologin::SCRUB_DEADLINE,
                        || bb_client::process::game_alive(&root, pid),
                    )
                })
                .await
                .expect("scrub thread");
                match r {
                    Ok(removed) => println!(
                        "  ok   scrub      reason {reason:?}, ticket line removed: {removed}"
                    ),
                    Err(e) => println!("  FAIL scrub      reason {reason:?}: {}: {e}", e.code),
                }
                match c.logout().await {
                    Ok(()) => println!("  ok   signout    bb-api session ended"),
                    Err(e) => println!("  warn signout    {}", e.code),
                }
            }
            if let Some(secs) = kill_after {
                std::thread::sleep(std::time::Duration::from_secs(secs));
                let _ = if cfg!(windows) {
                    std::process::Command::new("taskkill")
                        .args(["/PID", &pid.to_string()])
                        .status()
                } else {
                    std::process::Command::new("kill")
                        .arg(pid.to_string())
                        .status()
                };
            }
            let exit = waiter.join().expect("watch thread");
            println!(
                "game-exit pid {} code {:?} after {} s, crashed {}, new error files {:?}",
                exit.pid, exit.exit_code, exit.run_secs, exit.crashed, exit.new_error_files
            );
        }
        Cmd::HashTree { dir, out } => {
            let t0 = Instant::now();
            let m = hash_tree(&dir);
            write_json(&Some(out.clone()), &m);
            println!(
                "{} files hashed in {} ms -> {}",
                m.len(),
                t0.elapsed().as_millis(),
                out.display()
            );
        }
        Cmd::DiffTree { before, after } => {
            let rd = |p: &Path| -> std::collections::BTreeMap<String, String> {
                serde_json::from_slice(&std::fs::read(p).unwrap_or_else(|e| die(e)))
                    .unwrap_or_else(|e| die(e))
            };
            let (a, b) = (rd(&before), rd(&after));
            let mut n = 0;
            for (k, v) in &b {
                match a.get(k) {
                    None => {
                        println!("added    {k}");
                        n += 1;
                    }
                    Some(x) if x != v => {
                        println!("changed  {k}");
                        n += 1;
                    }
                    _ => {}
                }
            }
            for k in a.keys().filter(|k| !b.contains_key(*k)) {
                println!("removed  {k}");
                n += 1;
            }
            println!(
                "{n} differences ({} files before, {} after)",
                a.len(),
                b.len()
            );
        }
        Cmd::SeedExtras { feed, seed } => {
            let f = feed_cfg(&feed);
            let rel = engine.fetch(&f).await.unwrap_or_else(|e| die(e));
            for x in service::seed_extras(&seed, &rel.manifest, "pristine") {
                println!("{x}");
            }
        }
        Cmd::Realm { host } => {
            println!("{host}: {:?}", service::probe_realm(&host).await);
        }
    }
}

/// `play` on Linux: the runner from `BB_WINE_RUNNER` (default `auto`) / `BB_WINE_COMMAND`, the prefix from
/// `WINEPREFIX` (default `~/.local/share/Bronzebeard/Launcher/wine-prefix`, the launcher's managed prefix).
fn cli_wine_settings() -> bb_client::wine::WineSettings {
    let v = |k: &str| std::env::var(k).ok().filter(|s| !s.is_empty());
    let prefix = v("WINEPREFIX")
        .map(std::path::PathBuf::from)
        .unwrap_or_else(|| {
            let data = v("XDG_DATA_HOME")
                .map(std::path::PathBuf::from)
                .unwrap_or_else(|| {
                    std::path::PathBuf::from(v("HOME").unwrap_or_else(|| ".".into()))
                        .join(".local/share")
                });
            data.join("Bronzebeard/Launcher/wine-prefix")
        });
    bb_client::wine::WineSettings {
        runner: v("BB_WINE_RUNNER").unwrap_or_else(|| "auto".into()),
        command: v("BB_WINE_COMMAND").unwrap_or_default(),
        prefix,
        dxvk_hud_off: true,
    }
}
