//! `bb-publish` CLI (LAUNCHER.md Â§4.3). Exit codes: 0 ok, 1 validation, 2 IO, 3 signing, 4 feed inconsistent.

use std::path::{Path, PathBuf};
use std::process::ExitCode;

use bb_publish::build::{BuildOptions, build, prepare};
use bb_publish::feeddir::{FeedDir, Signer};
use bb_publish::mpq::{MpqCli, MpqLister};
use bb_publish::ops;
use bb_publish::sync;
use bb_publish::{PublishError, Result};
use clap::{Parser, Subcommand, ValueEnum};

#[derive(Parser)]
#[command(
    name = "bb-publish",
    version,
    about = "Publish Bronzebeard releases to the update feed"
)]
struct Cli {
    #[command(subcommand)]
    cmd: Cmd,
}

#[derive(Clone, Copy, ValueEnum)]
enum Prot {
    Dpapi,
    Passphrase,
}

#[derive(clap::Args)]
struct KeyArgs {
    /// Protected private key file (outside any git work tree).
    #[arg(long)]
    key: PathBuf,
    /// Environment variable holding the key passphrase (passphrase-protected keys only).
    #[arg(long, default_value = "BB_KEY_PASSPHRASE")]
    passphrase_env: String,
}

impl KeyArgs {
    fn signer(&self) -> Result<Signer> {
        let pass = std::env::var(&self.passphrase_env).ok();
        Signer::from_key_file(&self.key, pass.as_deref().map(str::as_bytes))
    }
}

#[derive(Subcommand)]
enum Cmd {
    /// New ed25519 key pair; prints the public key entry.
    Keygen {
        #[arg(long)]
        key_id: String,
        #[arg(long)]
        out: PathBuf,
        #[arg(long, value_enum)]
        protection: Option<Prot>,
        #[arg(long, default_value = "BB_KEY_PASSPHRASE")]
        passphrase_env: String,
        /// Also add the public key to this feed-keys.pub.json.
        #[arg(long)]
        pub_file: Option<PathBuf>,
    },
    /// Build a release from release.toml into the feed (channel pointer written last).
    Build {
        release: PathBuf,
        #[arg(long)]
        feed: PathBuf,
        #[arg(long)]
        dry_run: bool,
        /// Refuse every file whose origin is not `own`.
        #[arg(long)]
        public: bool,
        /// Protected signing key (required unless --dry-run).
        #[arg(long)]
        key: Option<PathBuf>,
        #[arg(long, default_value = "BB_KEY_PASSPHRASE")]
        passphrase_env: String,
        /// mpqcli v0.12.0 executable (or env BB_MPQCLI) for the DBFilesClient checks.
        #[arg(long)]
        mpqcli: Option<PathBuf>,
        /// Write the report as JSON here.
        #[arg(long)]
        report: Option<PathBuf>,
        /// Pre-download: publish as a scheduled release that goes live at this time (ISO 8601 with a zone,
        /// e.g. 2026-11-20T18:00:00Z or 2026-11-20T19:00:00+01:00). Launchers download it in the background
        /// and apply it at that time; the channel pointer moves with `go-live`.
        #[arg(long)]
        go_live: Option<String>,
    },
    /// Compare a release.toml or published version with another version or a channel.
    Diff {
        target: String,
        #[arg(long)]
        feed: PathBuf,
        #[arg(long, conflicts_with = "channel")]
        against: Option<String>,
        #[arg(long)]
        channel: Option<String>,
        #[arg(long)]
        mpqcli: Option<PathBuf>,
        #[arg(long)]
        json: bool,
    },
    /// Re-sign a test release for stable with the next stable sequence.
    Promote {
        #[arg(long)]
        feed: PathBuf,
        #[arg(long, default_value = "test")]
        from: String,
        #[arg(long, default_value = "stable")]
        to: String,
        #[arg(long)]
        version: String,
        #[command(flatten)]
        key: KeyArgs,
    },
    /// Publish an older release's file list as a new sequence (rollbackOf).
    Rollback {
        #[arg(long)]
        feed: PathBuf,
        #[arg(long)]
        channel: String,
        #[arg(long)]
        to: String,
        #[command(flatten)]
        key: KeyArgs,
    },
    /// Move a scheduled release onto its channel once its goLive has passed (copies the signed bytes; no key
    /// needed unless the channel moved since). Safe to run repeatedly (e.g. from Task Scheduler).
    GoLive {
        #[arg(long)]
        feed: PathBuf,
        /// One channel (default: every channel with a scheduled release).
        #[arg(long)]
        channel: Option<String>,
        /// Signing key: only needed when the channel got a newer sequence after scheduling.
        #[arg(long)]
        key: Option<PathBuf>,
        #[arg(long, default_value = "BB_KEY_PASSPHRASE")]
        passphrase_env: String,
    },
    /// Cancel a scheduled release (pre-downloads are discarded by launchers on their next check).
    Unschedule {
        #[arg(long)]
        feed: PathBuf,
        #[arg(long)]
        channel: String,
    },
    /// Check every signature and that every referenced object exists (--deep: re-hash).
    Verify {
        #[arg(long)]
        feed: PathBuf,
        /// feed-keys.pub.json with the pinned public keys.
        #[arg(long)]
        keys: PathBuf,
        #[arg(long)]
        deep: bool,
    },
    /// Releases per channel.
    List {
        #[arg(long)]
        feed: PathBuf,
    },
    /// Remove objects not referenced by the newest N releases or a channel pointer.
    Gc {
        #[arg(long)]
        feed: PathBuf,
        #[arg(long)]
        keep: usize,
        #[arg(long)]
        dry_run: bool,
    },
    /// Sign realm.json / news.json (writes <file>.sig).
    SignFile {
        file: PathBuf,
        #[command(flatten)]
        key: KeyArgs,
    },
    /// Check `<file>.sig` against pinned public keys (key backups' restore drill, signed aux files).
    VerifyFile {
        #[arg(long)]
        file: PathBuf,
        /// feed-keys.pub.json / updater-keys.pub.json
        #[arg(long)]
        keys: PathBuf,
    },
    /// Copy the feed to another root: objects → releases → history → aux → channels (last).
    /// Sub-feeds below it (`launcher-art/`) are verified and sent first, each in the same order.
    /// `--to` is a directory (local/UNC) or an rsync destination (`user@host:/srv/feed`).
    Sync {
        #[arg(long)]
        feed: PathBuf,
        #[arg(long)]
        to: String,
        /// feed-keys.pub.json; the source feed must pass `verify` before anything is sent.
        #[arg(long)]
        keys: PathBuf,
        #[arg(long)]
        dry_run: bool,
    },
    /// Print the updater key as Tauri's `plugins.updater.pubkey` (minisign format of the same ed25519 key).
    UpdaterPubkey {
        /// A pinned public key file (keys/updater-keys.pub.json) …
        #[arg(long, conflicts_with = "key")]
        pub_file: Option<PathBuf>,
        /// … or the private key file.
        #[arg(long)]
        key: Option<PathBuf>,
    },
    /// Publish a launcher installer for self-update: launcher/files/<installer> + .sig, then
    /// launcher/<channel>/update.json (Tauri updater format, signed with the updater key).
    LauncherPublish {
        #[arg(long)]
        feed: PathBuf,
        #[arg(long)]
        channel: String,
        /// The NSIS installer (<name>_<version>_x64-setup.exe).
        #[arg(long)]
        installer: PathBuf,
        #[arg(long)]
        version: String,
        #[arg(long, default_value = "")]
        notes: String,
        /// Feed URL written into update.json (the app rewrites the host to its configured feed).
        #[arg(long)]
        base_url: String,
        /// Signed downgrade (rollback of a bad launcher).
        #[arg(long)]
        rollback: bool,
        #[command(flatten)]
        key: KeyArgs,
    },
    /// Write a passphrase-protected copy of a key file (offline backup of a DPAPI key).
    KeyExport {
        #[command(flatten)]
        key: KeyArgs,
        /// Output file (e.g. on the backup USB stick). Must not exist yet.
        #[arg(long)]
        out: PathBuf,
        /// Environment variable holding the backup passphrase (≥ 12 characters).
        #[arg(long, default_value = "BB_BACKUP_PASSPHRASE")]
        backup_passphrase_env: String,
    },
}

fn mpq_lister(arg: &Option<PathBuf>) -> Option<MpqCli> {
    arg.clone()
        .or_else(|| std::env::var_os("BB_MPQCLI").map(PathBuf::from))
        .map(|exe| MpqCli { exe })
}

fn write_json<T: serde::Serialize>(path: &Path, v: &T) -> Result<()> {
    let b = serde_json::to_vec_pretty(v).map_err(|e| PublishError::Io(e.to_string()))?;
    bb_update::fsx::atomic_write(path, &b).map_err(|e| PublishError::Io(e.to_string()))
}

fn run(cli: Cli) -> Result<()> {
    match cli.cmd {
        Cmd::Keygen {
            key_id,
            out,
            protection,
            passphrase_env,
            pub_file,
        } => {
            let prot = protection.unwrap_or(if cfg!(windows) {
                Prot::Dpapi
            } else {
                Prot::Passphrase
            });
            let pass;
            let p = match prot {
                Prot::Dpapi => ops::Protection::Dpapi,
                Prot::Passphrase => {
                    pass = std::env::var(&passphrase_env).map_err(|_| {
                        PublishError::Signing(format!("set {passphrase_env} to the key passphrase"))
                    })?;
                    if pass.len() < 12 {
                        return Err(PublishError::Signing(
                            "passphrase must be at least 12 characters".into(),
                        ));
                    }
                    ops::Protection::Passphrase {
                        pass: pass.as_bytes(),
                        log_n: bb_sign::keyfile::DEFAULT_LOG_N,
                    }
                }
            };
            let (path, entry) = ops::keygen(&key_id, &out, p)?;
            println!("private key: {}", path.display());
            println!(
                "{}",
                serde_json::to_string_pretty(&entry).expect("serialises")
            );
            if let Some(pf) = pub_file {
                ops::merge_pub_key(&pf, entry)?;
                println!("public key added to {}", pf.display());
            }
        }
        Cmd::Build {
            release,
            feed,
            dry_run,
            public,
            key,
            passphrase_env,
            mpqcli,
            report,
            go_live,
        } => {
            let signer = match (key, dry_run) {
                (Some(k), false) => Some(
                    KeyArgs {
                        key: k,
                        passphrase_env,
                    }
                    .signer()?,
                ),
                (None, false) => {
                    return Err(PublishError::Signing(
                        "--key is required (or use --dry-run)".into(),
                    ));
                }
                _ => None,
            };
            let lister = mpq_lister(&mpqcli);
            let opts = BuildOptions {
                feed: &feed,
                dry_run,
                public,
                signer: signer.as_ref(),
                mpq: lister.as_ref().map(|l| l as &dyn MpqLister),
                now: None,
                go_live,
            };
            let p = build(&release, &opts)?;
            p.report.print();
            if let Some(r) = report {
                write_json(&r, &p.report)?;
            }
        }
        Cmd::Diff {
            target,
            feed,
            against,
            channel,
            mpqcli,
            json,
        } => {
            let fd = FeedDir::new(&feed);
            let new = if target.ends_with(".toml") {
                let lister = mpq_lister(&mpqcli);
                let opts = BuildOptions {
                    feed: &feed,
                    dry_run: true,
                    public: false,
                    signer: None,
                    mpq: lister.as_ref().map(|l| l as &dyn MpqLister),
                    now: None,
                    go_live: None,
                };
                prepare(Path::new(&target), &opts)?.manifest
            } else {
                fd.release(&target)?.ok_or_else(|| {
                    PublishError::Validation(format!("release {target} not found"))
                })?
            };
            let old =
                match (&against, &channel) {
                    (Some(v), _) => Some(fd.release(v)?.ok_or_else(|| {
                        PublishError::Validation(format!("release {v} not found"))
                    })?),
                    (None, Some(c)) => fd.channel(c)?,
                    (None, None) => fd.channel(&new.channel)?,
                };
            let r = ops::diff(&fd, old.as_ref(), &new);
            if json {
                println!("{}", serde_json::to_string_pretty(&r).expect("serialises"));
            } else {
                r.print();
            }
        }
        Cmd::Promote {
            feed,
            from,
            to,
            version,
            key,
        } => {
            let m = ops::promote(
                &FeedDir::new(&feed),
                &from,
                &to,
                &version,
                &key.signer()?,
                None,
            )?;
            println!(
                "promoted {} to {} as sequence {}",
                m.version, m.channel, m.sequence
            );
        }
        Cmd::Rollback {
            feed,
            channel,
            to,
            key,
        } => {
            let m = ops::rollback(&FeedDir::new(&feed), &channel, &to, &key.signer()?, None)?;
            println!(
                "{} now serves {} (rollbackOf) as sequence {}",
                m.channel, m.version, m.sequence
            );
        }
        Cmd::GoLive {
            feed,
            channel,
            key,
            passphrase_env,
        } => {
            let fd = FeedDir::new(&feed);
            let signer = key
                .map(|k| {
                    KeyArgs {
                        key: k,
                        passphrase_env,
                    }
                    .signer()
                })
                .transpose()?;
            let chans = match channel {
                Some(c) => vec![c],
                None => fd.scheduled_channels()?,
            };
            if chans.is_empty() {
                println!("go-live: nothing scheduled");
            }
            for ch in chans {
                match ops::go_live(&fd, &ch, signer.as_ref(), None)? {
                    ops::GoLive::NothingScheduled => println!("{ch}: nothing scheduled"),
                    ops::GoLive::NotYet { version, go_live } => {
                        println!("{ch}: {version} goes live at {go_live}; nothing changed")
                    }
                    ops::GoLive::Published {
                        version,
                        sequence,
                        resigned,
                    } => println!(
                        "{ch} now serves {version} as sequence {sequence}{}",
                        if resigned { " (re-signed)" } else { "" }
                    ),
                    ops::GoLive::Superseded {
                        version,
                        channel_version,
                    } => println!(
                        "{ch}: scheduled {version} is not newer than {channel_version}; scheduled pointer cancelled"
                    ),
                }
            }
        }
        Cmd::Unschedule { feed, channel } => match ops::unschedule(&FeedDir::new(&feed), &channel)?
        {
            Some(m) => println!(
                "{channel}: scheduled {} (goLive {}) cancelled",
                m.version,
                m.go_live.unwrap_or_default()
            ),
            None => println!("{channel}: nothing scheduled"),
        },
        Cmd::Verify { feed, keys, deep } => {
            let kb = std::fs::read(&keys)
                .map_err(|e| PublishError::Io(format!("{}: {e}", keys.display())))?;
            let tk = bb_sign::TrustedKeys::from_pub_json(&kb)
                .map_err(|e| PublishError::Signing(e.to_string()))?;
            let r = ops::verify(&FeedDir::new(&feed), &tk, deep)?;
            println!(
                "verify: {} manifests, {} objects{}",
                r.manifests,
                r.objects_checked,
                if deep { " (deep)" } else { "" }
            );
            for p in r.bad_signatures.iter().chain(&r.problems) {
                println!("  problem: {p}");
            }
            r.result()?;
            println!("VERIFY FEED: OK");
        }
        Cmd::List { feed } => {
            for e in ops::list(&FeedDir::new(&feed))? {
                println!(
                    "{:<7} seq {:>4}  {:<12} {}  {:>14} bytes{}{}{}",
                    e.channel,
                    e.sequence,
                    e.version,
                    e.created_at,
                    e.bytes,
                    e.rollback_of
                        .map(|r| format!("  rollbackOf {r}"))
                        .unwrap_or_default(),
                    if e.current { "  â† current" } else { "" },
                    e.scheduled_go_live
                        .map(|g| format!("  scheduled, goes live {g}"))
                        .unwrap_or_default()
                );
            }
        }
        Cmd::Gc {
            feed,
            keep,
            dry_run,
        } => {
            let r = ops::gc(&FeedDir::new(&feed), keep, dry_run)?;
            println!(
                "gc{}: keep {:?}, remove releases {:?}, {} objects ({} bytes)",
                if dry_run { " [dry run]" } else { "" },
                r.kept_releases,
                r.removed_releases,
                r.removed_objects,
                r.removed_bytes
            );
        }
        Cmd::SignFile { file, key } => {
            let out = ops::sign_file(&file, &key.signer()?)?;
            println!("wrote {}", out.display());
        }
        Cmd::VerifyFile { file, keys } => {
            let kb = std::fs::read(&keys)
                .map_err(|e| PublishError::Io(format!("{}: {e}", keys.display())))?;
            let tk = bb_sign::TrustedKeys::from_pub_json(&kb)
                .map_err(|e| PublishError::Signing(e.to_string()))?;
            let key_id = ops::verify_file(&file, &tk)?;
            println!("signature OK: {} signed by {key_id}", file.display());
        }
        Cmd::Sync {
            feed,
            to,
            keys,
            dry_run,
        } => {
            let kb = std::fs::read(&keys)
                .map_err(|e| PublishError::Io(format!("{}: {e}", keys.display())))?;
            let tk = bb_sign::TrustedKeys::from_pub_json(&kb)
                .map_err(|e| PublishError::Signing(e.to_string()))?;
            let fd = FeedDir::new(&feed);
            ops::verify(&fd, &tk, false)?.result()?;
            // the launcher-art sub-feed is signed with the same feed keys (D-036) and is sent too
            for (name, sub) in sync::sub_feeds(&fd) {
                println!("sub-feed {name}: verifying");
                ops::verify(&sub, &tk, false)?.result()?;
            }
            let r = sync::sync(&fd, &sync::SyncTarget::parse(&to), dry_run)?;
            r.print();
        }
        Cmd::UpdaterPubkey { pub_file, key } => {
            let vk = if let Some(p) = pub_file {
                let b = std::fs::read(&p)
                    .map_err(|e| PublishError::Io(format!("{}: {e}", p.display())))?;
                let f: bb_sign::PublicKeyFile =
                    serde_json::from_slice(&b).map_err(|e| PublishError::Signing(e.to_string()))?;
                let e = f
                    .keys
                    .first()
                    .ok_or_else(|| PublishError::Signing("no key in file".into()))?;
                bb_sign::TrustedKeys::from_pub_json(&b)
                    .map_err(|e| PublishError::Signing(e.to_string()))?;
                use base64::Engine as _;
                let raw = base64::engine::general_purpose::STANDARD
                    .decode(&e.public_key)
                    .map_err(|e| PublishError::Signing(e.to_string()))?;
                let arr: [u8; 32] = raw
                    .try_into()
                    .map_err(|_| PublishError::Signing("public key is not 32 bytes".into()))?;
                bb_sign::ed25519_dalek::VerifyingKey::from_bytes(&arr)
                    .map_err(|e| PublishError::Signing(e.to_string()))?
            } else if let Some(k) = key {
                let pass = std::env::var("BB_KEY_PASSPHRASE").ok();
                Signer::from_key_file(&k, pass.as_deref().map(str::as_bytes))?
                    .key
                    .verifying_key()
            } else {
                return Err(PublishError::Validation("pass --pub-file or --key".into()));
            };
            println!("{}", bb_sign::minisign::tauri_pubkey(&vk));
        }
        Cmd::LauncherPublish {
            feed,
            channel,
            installer,
            version,
            notes,
            base_url,
            rollback,
            key,
        } => {
            let s = key.signer()?;
            let r = bb_publish::launcher::publish_launcher(
                &feed,
                &bb_publish::launcher::LauncherRelease {
                    installer: &installer,
                    version: &version,
                    channel: &channel,
                    notes: &notes,
                    base_url: &base_url,
                    rollback,
                    now: None,
                },
                &s,
            )?;
            println!(
                "launcher {version} on {channel}: {} ({} bytes, sha256 {}), pointer {}",
                r.file.display(),
                r.bytes,
                r.sha256,
                r.update_json.display()
            );
        }
        Cmd::KeyExport {
            key,
            out,
            backup_passphrase_env,
        } => {
            let pass = std::env::var(&backup_passphrase_env).map_err(|_| {
                PublishError::Signing(format!(
                    "set {backup_passphrase_env} to the backup passphrase"
                ))
            })?;
            if pass.len() < 12 {
                return Err(PublishError::Signing(
                    "passphrase must be at least 12 characters".into(),
                ));
            }
            let s = key.signer()?;
            ops::key_export(&s, &out, pass.as_bytes())?;
            println!(
                "wrote passphrase-protected copy of {} to {}",
                s.key_id,
                out.display()
            );
        }
    }
    Ok(())
}

fn main() -> ExitCode {
    match run(Cli::parse()) {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("bb-publish: {e}");
            ExitCode::from(e.exit_code() as u8)
        }
    }
}
