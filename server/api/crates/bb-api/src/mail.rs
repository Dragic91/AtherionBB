//! Transactional email (WEBSITE §5.9): SMTP via lettre, or a dev "outbox" kept in memory (readable at
//! `/__dev/outbox` when dev endpoints are on). Sending never blocks or fails the request that triggered it
//! (no timing oracle, no error leak). Logs carry the subject and the recipient's domain only — never the body,
//! which can contain a token link.

use crate::config::EmailCfg;
use crate::security::iso;
use lettre::message::header::ContentType;
use lettre::transport::smtp::authentication::Credentials;
use lettre::{AsyncSmtpTransport, AsyncTransport, Message, Tokio1Executor};
use serde::Serialize;
use std::collections::VecDeque;
use std::sync::{Arc, Mutex};
use zeroize::Zeroizing;

#[derive(Debug, Clone, Serialize)]
pub struct OutboxEntry {
    pub to: String,
    pub subject: String,
    pub text: String,
    /// Site-relative link (e.g. `/account/verify/#t=…`), like the website mock's outbox.
    pub link: Option<String>,
    pub at: String,
}

pub struct Mailer {
    mode: String,
    from: String,
    base_url: String,
    outbox: Mutex<VecDeque<OutboxEntry>>,
    outbox_size: usize,
    smtp: Option<AsyncSmtpTransport<Tokio1Executor>>,
}

impl Mailer {
    pub fn new(cfg: &EmailCfg, base_url: &str, smtp_password: Option<&Zeroizing<String>>) -> Result<Arc<Self>, String> {
        let smtp = if cfg.mode == "smtp" {
            let b = match cfg.smtp_security.as_str() {
                "tls" => AsyncSmtpTransport::<Tokio1Executor>::relay(&cfg.smtp_host).map_err(|e| format!("smtp: {e}"))?,
                "starttls" => AsyncSmtpTransport::<Tokio1Executor>::starttls_relay(&cfg.smtp_host).map_err(|e| format!("smtp: {e}"))?,
                _ => {
                    let lo = cfg.smtp_host == "localhost" || cfg.smtp_host.parse::<std::net::IpAddr>().is_ok_and(|ip| ip.is_loopback());
                    if !lo {
                        return Err("email.smtp_security = plain is only allowed to a loopback host (Mailpit)".into());
                    }
                    AsyncSmtpTransport::<Tokio1Executor>::builder_dangerous(&cfg.smtp_host)
                }
            };
            let mut b = b.port(cfg.smtp_port);
            if !cfg.smtp_user.is_empty() {
                let pw = smtp_password.map(|p| p.to_string()).unwrap_or_default();
                b = b.credentials(Credentials::new(cfg.smtp_user.clone(), pw));
            }
            Some(b.build())
        } else {
            None
        };
        cfg.from.parse::<lettre::message::Mailbox>().map_err(|e| format!("email.from: {e}"))?;
        Ok(Arc::new(Self {
            mode: cfg.mode.clone(),
            from: cfg.from.clone(),
            base_url: base_url.trim_end_matches('/').to_string(),
            outbox: Mutex::new(VecDeque::new()),
            outbox_size: cfg.outbox_size.max(1),
            smtp,
        }))
    }

    /// Queue a message. `link` is site-relative; the text gets the absolute URL appended.
    pub fn send(self: &Arc<Self>, to: &str, subject: &str, text: &str, link: Option<String>) {
        let mut body = text.to_string();
        if let Some(l) = &link {
            body.push_str(&format!("\n\n{}{}\n", self.base_url, l));
        }
        body.push_str("\n— Bronzebeard\n(This is an automatic message. If you did not ask for it, you can ignore it.)\n");
        let domain = to.rsplit_once('@').map(|(_, d)| d.to_lowercase()).unwrap_or_default();
        match self.mode.as_str() {
            "outbox" => {
                let mut q = self.outbox.lock().unwrap_or_else(|e| e.into_inner());
                if q.len() >= self.outbox_size {
                    q.pop_front();
                }
                q.push_back(OutboxEntry {
                    to: to.to_lowercase(),
                    subject: subject.into(),
                    text: body,
                    link,
                    at: iso(crate::security::now()),
                });
                tracing::info!(subject, to_domain = %domain, "mail stored in dev outbox");
            }
            "smtp" => {
                let me = self.clone();
                let (to, subject) = (to.to_string(), subject.to_string());
                tokio::spawn(async move {
                    let msg = (|| -> Result<Message, String> {
                        Message::builder()
                            .from(me.from.parse().map_err(|e| format!("{e}"))?)
                            .to(to.parse().map_err(|e| format!("{e}"))?)
                            .subject(&subject)
                            .header(ContentType::TEXT_PLAIN)
                            .body(body)
                            .map_err(|e| format!("{e}"))
                    })();
                    let res = match (msg, &me.smtp) {
                        (Ok(m), Some(t)) => t.send(m).await.map(|_| ()).map_err(|e| e.to_string()),
                        (Err(e), _) => Err(e),
                        (_, None) => Err("no transport".into()),
                    };
                    match res {
                        Ok(()) => tracing::info!(subject, to_domain = %domain, "mail sent"),
                        Err(e) => tracing::warn!(subject, to_domain = %domain, error = %e, "mail failed"),
                    }
                });
            }
            _ => tracing::info!(subject, to_domain = %domain, "mail suppressed (email.mode = off)"),
        }
    }

    pub fn outbox(&self, to: Option<&str>) -> Vec<OutboxEntry> {
        let q = self.outbox.lock().unwrap_or_else(|e| e.into_inner());
        q.iter().filter(|m| to.is_none_or(|t| m.to == t.to_lowercase())).cloned().collect()
    }

    pub fn clear_outbox(&self) {
        self.outbox.lock().unwrap_or_else(|e| e.into_inner()).clear();
    }
}
