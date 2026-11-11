//! Structured logs (LAUNCHER.md §2.12): `%LOCALAPPDATA%\Bronzebeard\Launcher\logs\launcher-YYYYMMDD.jsonl`,
//! one JSON object per line `{ts, level, target, opId?, msg, fields?}`, 14 days / 50 MB cap,
//! tokens / passwords / Authorization redacted at the logging layer.

use std::fs::{File, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};
use std::sync::Mutex;

use serde_json::{Map, Value, json};
use tracing::field::{Field, Visit};
use tracing::level_filters::LevelFilter;
use tracing::{Event, Subscriber};
use tracing_subscriber::Layer;
use tracing_subscriber::layer::{Context, SubscriberExt};
use tracing_subscriber::util::SubscriberInitExt;

pub const KEEP_DAYS: i64 = 14;
pub const MAX_TOTAL_BYTES: u64 = 50 * 1024 * 1024;
const REDACTED: &str = "[REDACTED]";
const SENSITIVE: [&str; 7] = [
    "token",
    "password",
    "authorization",
    "secret",
    "passphrase",
    "session",
    "cookie",
];

fn is_sensitive(name: &str) -> bool {
    let n = name.to_ascii_lowercase();
    SENSITIVE.iter().any(|s| n.contains(s))
}

/// Redact secrets inside free text: `Bearer <x>` and `<sensitive-key>=<x>` / `<sensitive-key>: <x>`.
pub fn redact_text(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    let mut rest = s;
    'outer: while !rest.is_empty() {
        let lower = rest.to_ascii_lowercase();
        // earliest marker
        let mut best: Option<(usize, usize)> = None; // (start of value, marker index)
        if let Some(i) = lower.find("bearer ") {
            best = Some((i + "bearer ".len(), i));
        }
        for key in SENSITIVE {
            let mut from = 0;
            while let Some(j) = lower[from..].find(key) {
                let k = from + j;
                let mut e = k + key.len();
                // allow suffixes like feedToken / sessionId: skip identifier chars
                while e < lower.len()
                    && (lower.as_bytes()[e].is_ascii_alphanumeric() || lower.as_bytes()[e] == b'_')
                {
                    e += 1;
                }
                let after = &lower[e..];
                let sep = after
                    .char_indices()
                    .take_while(|(_, c)| matches!(c, ' ' | '"' | '\''))
                    .count();
                if let Some(c) = after[sep..].chars().next()
                    && (c == '=' || c == ':')
                {
                    let mut v = e + sep + 1;
                    while v < lower.len() && matches!(lower.as_bytes()[v], b' ' | b'"' | b'\'') {
                        v += 1;
                    }
                    if lower[v..].starts_with("bearer ") {
                        v += "bearer ".len();
                    }
                    if best.is_none_or(|(_, m)| k < m) {
                        best = Some((v, k));
                    }
                    break;
                }
                from = e;
            }
        }
        match best {
            None => {
                out.push_str(rest);
                break 'outer;
            }
            Some((v, _)) => {
                out.push_str(&rest[..v]);
                let tail = &rest[v..];
                let end = tail
                    .find(|c: char| {
                        c.is_whitespace() || matches!(c, '"' | '\'' | ',' | ';' | '&' | '}' | ')')
                    })
                    .unwrap_or(tail.len());
                if end > 0 {
                    out.push_str(REDACTED);
                }
                rest = &tail[end..];
            }
        }
    }
    out
}

#[derive(Default)]
struct Fields {
    msg: String,
    op_id: Option<String>,
    rest: Map<String, Value>,
}

impl Visit for Fields {
    fn record_debug(&mut self, field: &Field, value: &dyn std::fmt::Debug) {
        self.record_str(field, &format!("{value:?}"));
    }
    fn record_str(&mut self, field: &Field, value: &str) {
        let name = field.name();
        if name == "message" {
            self.msg = redact_text(value);
        } else if name == "op_id" || name == "opId" {
            self.op_id = Some(value.to_string());
        } else if is_sensitive(name) {
            self.rest.insert(name.to_string(), json!(REDACTED));
        } else {
            self.rest
                .insert(name.to_string(), json!(redact_text(value)));
        }
    }
    fn record_i64(&mut self, field: &Field, value: i64) {
        self.rest.insert(field.name().into(), json!(value));
    }
    fn record_u64(&mut self, field: &Field, value: u64) {
        self.rest.insert(field.name().into(), json!(value));
    }
    fn record_bool(&mut self, field: &Field, value: bool) {
        self.rest.insert(field.name().into(), json!(value));
    }
}

/// Appends to `launcher-<UTC date>.jsonl`, switching files at midnight UTC.
pub struct DailyFile {
    dir: PathBuf,
    day: String,
    file: Option<File>,
}

impl DailyFile {
    pub fn new(dir: &Path) -> Self {
        Self {
            dir: dir.to_path_buf(),
            day: String::new(),
            file: None,
        }
    }

    fn write_line(&mut self, line: &str) {
        let fmt = time::macros::format_description!("[year][month][day]");
        let day = time::OffsetDateTime::now_utc()
            .format(&fmt)
            .expect("formats");
        if day != self.day || self.file.is_none() {
            let _ = std::fs::create_dir_all(&self.dir);
            self.file = OpenOptions::new()
                .create(true)
                .append(true)
                .open(self.dir.join(format!("launcher-{day}.jsonl")))
                .ok();
            self.day = day;
        }
        if let Some(f) = &mut self.file {
            let _ = f.write_all(line.as_bytes());
            let _ = f.write_all(b"\n");
        }
    }
}

pub struct JsonLayer {
    out: Mutex<DailyFile>,
}

impl<S: Subscriber> Layer<S> for JsonLayer {
    fn on_event(&self, event: &Event<'_>, _ctx: Context<'_, S>) {
        let mut f = Fields::default();
        event.record(&mut f);
        let meta = event.metadata();
        let mut o = Map::new();
        o.insert("ts".into(), json!(crate::now_rfc3339_millis()));
        o.insert("level".into(), json!(meta.level().as_str()));
        o.insert("target".into(), json!(meta.target()));
        if let Some(id) = f.op_id {
            o.insert("opId".into(), json!(id));
        }
        o.insert("msg".into(), json!(f.msg));
        if !f.rest.is_empty() {
            o.insert("fields".into(), Value::Object(f.rest));
        }
        let line = Value::Object(o).to_string();
        if let Ok(mut out) = self.out.lock() {
            out.write_line(&line);
        }
    }
}

/// Delete logs older than 14 days, then the oldest until the folder is under 50 MB.
pub fn prune(dir: &Path, today: time::Date) {
    let Ok(rd) = std::fs::read_dir(dir) else {
        return;
    };
    let fmt = time::macros::format_description!("[year][month][day]");
    let mut files: Vec<(String, PathBuf, u64)> = vec![];
    for e in rd.flatten() {
        let name = e.file_name().to_string_lossy().to_string();
        let Some(day) = name
            .strip_prefix("launcher-")
            .and_then(|n| n.strip_suffix(".jsonl"))
        else {
            continue;
        };
        let size = e.metadata().map(|m| m.len()).unwrap_or(0);
        match time::Date::parse(day, &fmt) {
            Ok(d) if (today - d).whole_days() > KEEP_DAYS => {
                let _ = std::fs::remove_file(e.path());
            }
            Ok(_) => files.push((day.to_string(), e.path(), size)),
            Err(_) => {}
        }
    }
    files.sort();
    let mut total: u64 = files.iter().map(|f| f.2).sum();
    for (_, p, size) in files {
        if total <= MAX_TOTAL_BYTES {
            break;
        }
        if std::fs::remove_file(&p).is_ok() {
            total -= size;
        }
    }
}

pub fn level_filter(level: &str) -> LevelFilter {
    match level {
        "trace" => LevelFilter::TRACE,
        "debug" => LevelFilter::DEBUG,
        _ => LevelFilter::INFO,
    }
}

/// Install the global subscriber. Safe to call once per process.
pub fn init(dir: &Path, level: &str) {
    prune(dir, time::OffsetDateTime::now_utc().date());
    let layer = JsonLayer {
        out: Mutex::new(DailyFile::new(dir)),
    }
    .with_filter(level_filter(level));
    let _ = tracing_subscriber::registry().with(layer).try_init();
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn redacts_bearer_and_key_values() {
        let cases = [
            ("Authorization: Bearer abc.def-123", "abc.def"),
            ("token=abcd1234 next", "abcd1234"),
            ("feedToken: \"xyz789\"", "xyz789"),
            ("{\"password\":\"hunter2\"}", "hunter2"),
            ("sessionId=s3cr3t&x=1", "s3cr3t"),
            ("PASSPHRASE = longpass", "longpass"),
        ];
        for (input, secret) in cases {
            let r = redact_text(input);
            if secret != "[REDACTED]" {
                assert!(!r.contains(secret), "{input} → {r}");
            }
            assert!(r.contains(REDACTED), "{input} → {r}");
        }
        assert_eq!(
            redact_text("plain message, nothing secret"),
            "plain message, nothing secret"
        );
        assert_eq!(
            redact_text("tokens are fine without a value"),
            "tokens are fine without a value"
        );
    }

    #[test]
    fn writes_json_lines_and_redacts_fields() {
        let t = tempfile::tempdir().unwrap();
        let layer = JsonLayer {
            out: Mutex::new(DailyFile::new(t.path())),
        };
        let sub = tracing_subscriber::registry().with(layer.with_filter(LevelFilter::INFO));
        tracing::subscriber::with_default(sub, || {
            tracing::info!(
                op_id = "op-1",
                feed_token = "SECRET1",
                files = 3u64,
                "fetched with Bearer SECRET2"
            );
            tracing::debug!("filtered out");
        });
        let files: Vec<_> = std::fs::read_dir(t.path()).unwrap().flatten().collect();
        assert_eq!(files.len(), 1);
        let name = files[0].file_name().to_string_lossy().to_string();
        assert!(
            name.starts_with("launcher-") && name.ends_with(".jsonl"),
            "{name}"
        );
        let text = std::fs::read_to_string(files[0].path()).unwrap();
        assert!(
            !text.contains("SECRET1") && !text.contains("SECRET2"),
            "{text}"
        );
        let lines: Vec<&str> = text.lines().collect();
        assert_eq!(lines.len(), 1);
        let v: Value = serde_json::from_str(lines[0]).unwrap();
        assert_eq!(v["level"], "INFO");
        assert_eq!(v["opId"], "op-1");
        assert_eq!(v["fields"]["files"], 3);
        assert_eq!(v["fields"]["feed_token"], REDACTED);
        assert!(v["ts"].as_str().unwrap().ends_with('Z'));
        assert!(v["target"].is_string() && v["msg"].as_str().unwrap().contains(REDACTED));
    }

    #[test]
    fn prune_by_age_and_size() {
        let t = tempfile::tempdir().unwrap();
        let today = time::macros::date!(2026 - 11 - 20);
        for (day, size) in [
            ("20261101", 10usize),
            ("20261110", 30 * 1024 * 1024),
            ("20261119", 30 * 1024 * 1024),
            ("20261120", 10),
        ] {
            std::fs::write(
                t.path().join(format!("launcher-{day}.jsonl")),
                vec![b'x'; size],
            )
            .unwrap();
        }
        std::fs::write(t.path().join("other.txt"), b"keep").unwrap();
        prune(t.path(), today);
        let mut left: Vec<String> = std::fs::read_dir(t.path())
            .unwrap()
            .flatten()
            .map(|e| e.file_name().to_string_lossy().to_string())
            .collect();
        left.sort();
        // 20261101 is > 14 days old; 20261110 is dropped to get under 50 MB
        assert_eq!(
            left,
            vec![
                "launcher-20261119.jsonl",
                "launcher-20261120.jsonl",
                "other.txt"
            ]
        );
    }
}
