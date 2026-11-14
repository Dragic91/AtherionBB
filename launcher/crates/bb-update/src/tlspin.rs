//! Optional TLS pinning of the feed host (`feedCaPin`, LAUNCHER.md §2.8 / §5).
//!
//! No pin: the normal client (rustls-platform-verifier = the Windows / system roots), unchanged.
//! Pin set: the server is accepted only if one certificate of the chain it **presents** (leaf,
//! intermediate, or the root when the server sends it) has `SHA-256(DER) == pin`; the leaf is then
//! fully validated by rustls-webpki (name, validity, EKU, chain signatures) with that certificate as
//! the only trust anchor. The system roots are not consulted, so a pin also refuses a publicly
//! trusted certificate for the same name.
//!
//! Caddy `tls internal` sends `leaf + intermediate` only and rotates the intermediate every 7 days,
//! so the pin is the Caddy **root** and the feed site needs `tls { issuer internal { sign_with_root } }`
//! (chain = `leaf + root`, leaf signed by the 10-year root). `server/feed/ca-pin.ps1` prints the pin.

use std::sync::Arc;
use std::time::Duration;

use rustls::client::WebPkiServerVerifier;
use rustls::client::danger::{HandshakeSignatureValid, ServerCertVerified, ServerCertVerifier};
use rustls::crypto::CryptoProvider;
use rustls::pki_types::{CertificateDer, ServerName, UnixTime};
use rustls::{DigitallySignedStruct, RootCertStore, SignatureScheme};
use sha2::{Digest, Sha256};

use crate::error::{Error, Result};

pub use rustls::ClientConfig;

/// A parsed `feedCaPin`: SHA-256 of one certificate's DER.
#[derive(Clone, Copy, PartialEq, Eq)]
pub struct CaPin(pub [u8; 32]);

impl std::fmt::Debug for CaPin {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "CaPin({})", hex::encode(self.0))
    }
}

impl CaPin {
    /// 64 hex digits; upper case and `:`/space separators (OpenSSL / certutil fingerprint style) are accepted.
    pub fn parse(s: &str) -> Result<Self> {
        let clean: String = s
            .chars()
            .filter(|c| !matches!(c, ':' | ' '))
            .collect::<String>()
            .to_ascii_lowercase();
        let mut out = [0u8; 32];
        if clean.len() != 64 || hex::decode_to_slice(&clean, &mut out).is_err() {
            return Err(Error::FeedMisconfigured(
                "feedCaPin is not a SHA-256 (64 hex digits)".into(),
            ));
        }
        Ok(Self(out))
    }

    pub fn of_der(der: &[u8]) -> Self {
        Self(Sha256::digest(der).into())
    }
}

/// The verifier used when a pin is set (see the module docs).
#[derive(Debug)]
pub struct PinnedVerifier {
    pin: CaPin,
    provider: Arc<CryptoProvider>,
}

impl PinnedVerifier {
    pub fn new(pin: CaPin) -> Self {
        Self {
            pin,
            provider: Arc::new(rustls::crypto::ring::default_provider()),
        }
    }
}

impl ServerCertVerifier for PinnedVerifier {
    fn verify_server_cert(
        &self,
        end_entity: &CertificateDer<'_>,
        intermediates: &[CertificateDer<'_>],
        server_name: &ServerName<'_>,
        ocsp_response: &[u8],
        now: UnixTime,
    ) -> std::result::Result<ServerCertVerified, rustls::Error> {
        let anchor = std::iter::once(end_entity)
            .chain(intermediates)
            .find(|c| CaPin::of_der(c.as_ref()) == self.pin)
            .ok_or_else(|| {
                rustls::Error::General(
                    "feed certificate chain does not contain the pinned certificate (feedCaPin)"
                        .into(),
                )
            })?;
        let mut roots = RootCertStore::empty();
        roots
            .add(anchor.clone().into_owned())
            .map_err(|e| rustls::Error::General(format!("pinned certificate unusable: {e}")))?;
        let inner =
            WebPkiServerVerifier::builder_with_provider(Arc::new(roots), self.provider.clone())
                .build()
                .map_err(|e| rustls::Error::General(format!("pinned verifier: {e}")))?;
        inner.verify_server_cert(end_entity, intermediates, server_name, ocsp_response, now)
    }

    fn verify_tls12_signature(
        &self,
        message: &[u8],
        cert: &CertificateDer<'_>,
        dss: &DigitallySignedStruct,
    ) -> std::result::Result<HandshakeSignatureValid, rustls::Error> {
        rustls::crypto::verify_tls12_signature(
            message,
            cert,
            dss,
            &self.provider.signature_verification_algorithms,
        )
    }

    fn verify_tls13_signature(
        &self,
        message: &[u8],
        cert: &CertificateDer<'_>,
        dss: &DigitallySignedStruct,
    ) -> std::result::Result<HandshakeSignatureValid, rustls::Error> {
        rustls::crypto::verify_tls13_signature(
            message,
            cert,
            dss,
            &self.provider.signature_verification_algorithms,
        )
    }

    fn supported_verify_schemes(&self) -> Vec<SignatureScheme> {
        self.provider
            .signature_verification_algorithms
            .supported_schemes()
    }
}

/// rustls client config for a pinned feed (ring, TLS 1.2 + 1.3, ALPN h2 / http/1.1).
pub fn client_config(pin: CaPin) -> Result<rustls::ClientConfig> {
    let provider = Arc::new(rustls::crypto::ring::default_provider());
    let mut cfg = rustls::ClientConfig::builder_with_provider(provider)
        .with_safe_default_protocol_versions()
        .map_err(|e| Error::Internal(format!("tls config: {e}")))?
        .dangerous()
        .with_custom_certificate_verifier(Arc::new(PinnedVerifier::new(pin)))
        .with_no_client_auth();
    cfg.alpn_protocols = vec![b"h2".to_vec(), b"http/1.1".to_vec()];
    Ok(cfg)
}

/// Applies `pin` (if any) to a reqwest builder; `None` leaves the builder untouched (normal roots).
/// Used by the feed / download clients here and by the shell's self-updater (`configure_client`).
pub fn apply(b: reqwest::ClientBuilder, pin: Option<CaPin>) -> Result<reqwest::ClientBuilder> {
    Ok(match pin {
        None => b,
        Some(p) => b.tls_backend_preconfigured(client_config(p)?),
    })
}

/// [`crate::download::http_client`] with an optional `feedCaPin` (hex; malformed = refused, never ignored).
pub fn http_client(connect_timeout: Duration, pin: Option<&str>) -> Result<reqwest::Client> {
    let pin = pin.map(CaPin::parse).transpose()?;
    let _ = rustls::crypto::ring::default_provider().install_default();
    apply(crate::download::base_builder(connect_timeout), pin)?
        .build()
        .map_err(|e| Error::Internal(format!("http client: {e}")))
}

/// `e: source: source …` (reqwest's own Display hides why a TLS handshake failed, e.g. a pin mismatch).
pub fn error_chain(e: &(dyn std::error::Error + 'static)) -> String {
    let mut out = e.to_string();
    let mut cur = e.source();
    while let Some(s) = cur {
        let t = s.to_string();
        if !out.contains(&t) {
            out.push_str(": ");
            out.push_str(&t);
        }
        cur = s.source();
    }
    out
}
