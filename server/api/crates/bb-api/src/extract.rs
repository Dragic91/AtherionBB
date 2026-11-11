//! Request extractors: client IP (trusted-proxy aware) and strict JSON bodies with our error format.

use crate::error::ApiError;
use crate::security::client_ip;
use crate::AppState;
use axum::body::Bytes;
use axum::extract::{ConnectInfo, FromRequest, FromRequestParts, Request};
use axum::http::request::Parts;
use axum::http::{header, HeaderMap};
use serde::de::DeserializeOwned;
use std::net::{IpAddr, SocketAddr};

#[derive(Clone, Copy, Debug)]
pub struct ClientIp(pub IpAddr);

impl FromRequestParts<AppState> for ClientIp {
    type Rejection = ApiError;
    async fn from_request_parts(parts: &mut Parts, state: &AppState) -> Result<Self, Self::Rejection> {
        Ok(ClientIp(ip_of(parts, state)))
    }
}

pub fn ip_of(parts: &Parts, state: &AppState) -> IpAddr {
    let peer = parts.extensions.get::<ConnectInfo<SocketAddr>>().map(|c| c.0.ip());
    let xff = parts.headers.get("x-forwarded-for").and_then(|v| v.to_str().ok());
    client_ip(peer, xff, &state.trusted)
}

pub fn is_json(headers: &HeaderMap) -> bool {
    headers
        .get(header::CONTENT_TYPE)
        .and_then(|v| v.to_str().ok())
        .map(|v| v.split(';').next().unwrap_or("").trim().eq_ignore_ascii_case("application/json"))
        .unwrap_or(false)
}

/// JSON body; an empty body counts as `{}`. Non-JSON content types are refused (cross-site HTML forms cannot send
/// `application/json`, WEBSITE §5.6 rule 3).
pub struct JsonBody<T>(pub T);

impl<T: DeserializeOwned> FromRequest<AppState> for JsonBody<T> {
    type Rejection = ApiError;
    async fn from_request(req: Request, state: &AppState) -> Result<Self, Self::Rejection> {
        let json = is_json(req.headers());
        let bytes = Bytes::from_request(req, state).await.map_err(|_| ApiError::bad_body("Body too large or unreadable"))?;
        let slice: &[u8] = if bytes.iter().all(u8::is_ascii_whitespace) { b"{}" } else { &bytes };
        if !json && slice != b"{}" {
            return Err(ApiError::bad_body("Body must be JSON (Content-Type: application/json)"));
        }
        serde_json::from_slice(slice)
            .map(JsonBody)
            .map_err(|_| ApiError::bad_body("Body must be a JSON object with the documented fields"))
    }
}
