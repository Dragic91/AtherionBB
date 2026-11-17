//! Feed client for small signed JSON files (§3.3 "Fetch limits", §3.4).

use std::time::Duration;

use bb_manifest::{MAX_BODY_BYTES, Manifest};
use bb_sign::TrustedKeys;
use reqwest::header::{AUTHORIZATION, CACHE_CONTROL, DATE};
use time::OffsetDateTime;

use crate::error::{Error, Result};
use crate::trust::{self, Request, TrustStore};

pub struct FeedClient {
    pub base_url: url::Url,
    pub token: Option<String>,
    /// Expected manifest product (`None` = the game client; `Some(ART_PRODUCT)` for the launcher-art sub-feed).
    pub product: Option<String>,
    client: reqwest::Client,
    timeout: Duration,
}

impl FeedClient {
    pub fn new(base_url: url::Url, token: Option<String>) -> Result<Self> {
        Self::with_ca_pin(base_url, token, None)
    }

    /// `ca_pin` = `feedCaPin` (see [`crate::tlspin`]); `None` = system roots.
    pub fn with_ca_pin(
        base_url: url::Url,
        token: Option<String>,
        ca_pin: Option<&str>,
    ) -> Result<Self> {
        Ok(Self {
            base_url,
            token,
            product: None,
            client: crate::tlspin::http_client(Duration::from_secs(15), ca_pin)?,
            timeout: Duration::from_secs(30),
        })
    }

    /// GET a small file: no-store, no redirects, 30 s timeout, 32 MiB cap.
    pub async fn get(&self, rel: &str) -> Result<Vec<u8>> {
        Ok(self.get_dated(rel).await?.0)
    }

    /// [`Self::get`] plus the response's `Date` header (the feed's clock, used for go-live, §3.13).
    pub async fn get_dated(&self, rel: &str) -> Result<(Vec<u8>, Option<OffsetDateTime>)> {
        let url = self
            .base_url
            .join(rel)
            .map_err(|e| Error::Internal(e.to_string()))?;
        let fut = async {
            let mut req = self.client.get(url).header(CACHE_CONTROL, "no-store");
            if let Some(t) = &self.token {
                req = req.header(AUTHORIZATION, format!("Bearer {t}"));
            }
            let mut resp = req
                .send()
                .await
                .map_err(|e| Error::Network(crate::tlspin::error_chain(&e)))?;
            let st = resp.status().as_u16();
            match st {
                200 => {}
                404 => return Err(Error::NoRelease),
                401 | 403 => return Err(Error::Auth(st)),
                429 | 500..=599 => return Err(Error::FeedBusy(st)),
                300..=399 => return Err(Error::FeedMisconfigured(format!("redirect {st}"))),
                _ => return Err(Error::Network(format!("HTTP {st}"))),
            }
            let date = resp
                .headers()
                .get(DATE)
                .and_then(|v| v.to_str().ok())
                .and_then(crate::predownload::parse_http_date);
            if resp
                .content_length()
                .is_some_and(|l| l as usize > MAX_BODY_BYTES)
            {
                return Err(Error::Manifest(bb_manifest::ManifestError::TooLarge));
            }
            let mut out = Vec::new();
            while let Some(c) = resp
                .chunk()
                .await
                .map_err(|e| Error::Network(e.to_string()))?
            {
                if out.len() + c.len() > MAX_BODY_BYTES {
                    return Err(Error::Manifest(bb_manifest::ManifestError::TooLarge));
                }
                out.extend_from_slice(&c);
            }
            Ok((out, date))
        };
        tokio::time::timeout(self.timeout, fut)
            .await
            .map_err(|_| Error::Network("timeout".into()))?
    }

    /// Fetch + verify `channels/<channel>.json` (or the pinned release), apply anti-rollback.
    pub async fn fetch_manifest(
        &self,
        req: Request<'_>,
        keys: &TrustedKeys,
        trust: &mut TrustStore,
        now: OffsetDateTime,
    ) -> Result<(Manifest, Vec<u8>)> {
        let rel = match req {
            Request::Channel(c) => format!("channels/{c}.json"),
            Request::Pinned { version, .. } => format!("releases/{version}/manifest.json"),
        };
        let bytes = self.get(&rel).await?;
        let sig = match self.get(&format!("{rel}.sig")).await {
            Err(Error::NoRelease) => {
                return Err(Error::Signature(bb_sign::SignError::Malformed(
                    "missing .sig".into(),
                )));
            }
            r => r?,
        };
        let m =
            trust::accept_product(&bytes, &sig, keys, req, trust, now, self.product.as_deref())?;
        Ok((m, bytes))
    }
}

/// An accepted scheduled release (§3.13) with its exact signed bytes.
#[derive(Debug, Clone)]
pub struct ScheduledFetch {
    pub manifest: Manifest,
    pub bytes: Vec<u8>,
    pub sig: Vec<u8>,
    /// The feed's `Date` header when it sent the pointer.
    pub server_time: Option<OffsetDateTime>,
}

impl FeedClient {
    /// Fetch + verify `channels/<channel>.scheduled.json` against the channel's `current` release.
    /// `Ok(None)`: nothing scheduled (404) or the scheduled release is not newer than `current`.
    pub async fn fetch_scheduled(
        &self,
        current: &Manifest,
        keys: &TrustedKeys,
        trust: &mut TrustStore,
        now: OffsetDateTime,
    ) -> Result<Option<ScheduledFetch>> {
        let rel = crate::predownload::scheduled_rel(&current.channel);
        let (bytes, server_time) = match self.get_dated(&rel).await {
            Err(Error::NoRelease) => return Ok(None),
            r => r?,
        };
        let sig = match self.get(&format!("{rel}.sig")).await {
            Err(Error::NoRelease) => {
                return Err(Error::Signature(bb_sign::SignError::Malformed(
                    "missing .sig".into(),
                )));
            }
            r => r?,
        };
        Ok(
            crate::predownload::accept_scheduled(&bytes, &sig, keys, current, trust, now)?.map(
                |manifest| ScheduledFetch {
                    manifest,
                    bytes,
                    sig,
                    server_time,
                },
            ),
        )
    }
}
