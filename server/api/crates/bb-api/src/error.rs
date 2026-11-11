//! Error responses: `{error:{code, message, field?, fields?, retryAfter?}}` with the stable codes of WEBSITE §5.3.

use axum::http::{header, HeaderValue, StatusCode};
use axum::response::{IntoResponse, Response};
use serde::Serialize;

#[derive(Debug, Clone, Serialize)]
pub struct FieldError {
    pub field: &'static str,
    pub code: &'static str,
    pub message: String,
}

#[derive(Debug)]
pub struct ApiError {
    pub status: StatusCode,
    pub code: &'static str,
    pub message: String,
    pub field: Option<&'static str>,
    pub fields: Vec<FieldError>,
    pub retry_after: Option<u64>,
}

pub type ApiResult<T> = Result<T, ApiError>;

impl ApiError {
    pub fn new(status: StatusCode, code: &'static str, message: impl Into<String>) -> Self {
        Self {
            status,
            code,
            message: message.into(),
            field: None,
            fields: vec![],
            retry_after: None,
        }
    }
    pub fn field(mut self, f: &'static str) -> Self {
        self.field = Some(f);
        self
    }
    pub fn invalid(field: &'static str, message: impl Into<String>) -> Self {
        Self::new(StatusCode::BAD_REQUEST, "invalid_input", message).field(field)
    }
    pub fn invalid_fields(fields: Vec<FieldError>) -> Self {
        let first = fields[0].clone();
        let mut e = Self::new(StatusCode::BAD_REQUEST, "invalid_input", first.message).field(first.field);
        e.fields = fields;
        e
    }
    pub fn bad_body(message: impl Into<String>) -> Self {
        Self::new(StatusCode::BAD_REQUEST, "invalid_input", message)
    }
    pub fn unauthorized() -> Self {
        Self::new(StatusCode::UNAUTHORIZED, "unauthorized", "Not logged in")
    }
    pub fn invalid_credentials(field: Option<&'static str>) -> Self {
        let mut e = Self::new(StatusCode::UNAUTHORIZED, "invalid_credentials", "Invalid credentials");
        e.field = field;
        e
    }
    pub fn forbidden(message: impl Into<String>) -> Self {
        Self::new(StatusCode::FORBIDDEN, "forbidden", message)
    }
    pub fn locked(message: impl Into<String>) -> Self {
        Self::new(StatusCode::FORBIDDEN, "locked", message)
    }
    pub fn not_found() -> Self {
        Self::new(StatusCode::NOT_FOUND, "not_found", "Not found")
    }
    pub fn conflict(code: &'static str, message: impl Into<String>) -> Self {
        Self::new(StatusCode::CONFLICT, code, message)
    }
    pub fn rate_limited(retry_after: u64) -> Self {
        let mut e = Self::new(StatusCode::TOO_MANY_REQUESTS, "rate_limited", "Too many attempts");
        e.retry_after = Some(retry_after.max(1));
        e
    }
    pub fn token_invalid() -> Self {
        Self::new(StatusCode::BAD_REQUEST, "token_invalid", "Token invalid")
    }
    pub fn token_expired() -> Self {
        Self::new(StatusCode::BAD_REQUEST, "token_expired", "Token expired")
    }
    pub fn unavailable(message: impl Into<String>) -> Self {
        Self::new(StatusCode::SERVICE_UNAVAILABLE, "unavailable", message)
    }
    /// Internal failure: logged with its cause (never request bodies), answered with a generic 503.
    pub fn internal(context: &str, err: impl std::fmt::Display) -> Self {
        tracing::error!(context, error = %err, "internal error");
        Self::unavailable("Service temporarily unavailable")
    }
}

impl From<sqlx::Error> for ApiError {
    fn from(e: sqlx::Error) -> Self {
        Self::internal("database", e)
    }
}

#[derive(Serialize)]
struct Body<'a> {
    error: Inner<'a>,
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct Inner<'a> {
    code: &'a str,
    message: &'a str,
    #[serde(skip_serializing_if = "Option::is_none")]
    field: Option<&'a str>,
    #[serde(skip_serializing_if = "<[FieldError]>::is_empty")]
    fields: &'a [FieldError],
    #[serde(skip_serializing_if = "Option::is_none")]
    retry_after: Option<u64>,
}

impl IntoResponse for ApiError {
    fn into_response(self) -> Response {
        let body = serde_json::to_vec(&Body {
            error: Inner {
                code: self.code,
                message: &self.message,
                field: self.field,
                fields: &self.fields,
                retry_after: self.retry_after,
            },
        })
        .unwrap_or_default();
        let mut res = (self.status, body).into_response();
        let h = res.headers_mut();
        h.insert(header::CONTENT_TYPE, HeaderValue::from_static("application/json; charset=utf-8"));
        if let Some(r) = self.retry_after {
            if let Ok(v) = HeaderValue::from_str(&r.to_string()) {
                h.insert(header::RETRY_AFTER, v);
            }
        }
        res
    }
}
