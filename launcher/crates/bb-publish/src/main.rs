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
    /// Copy the feed to another root: objects → releases → history → aux → channels (last).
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
                    "{:<7} seq {:>4}  {:<12} {}  {:>14} bytes{}{}",
                    e.channel,
                    e.sequence,
                    e.version,
                    e.created_at,
                    e.bytes,
                    e.rollback_of
                        .map(|r| format!("  rollbackOf {r}"))
                        .unwrap_or_default(),
                    if e.current { "  â† current" } else { "" }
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
            let r = sync::sync(&fd, &sync::SyncTarget::parse(&to), dry_run)?;
            r.print();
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
