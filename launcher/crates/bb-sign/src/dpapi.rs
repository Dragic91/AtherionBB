//! Windows DPAPI (`CryptProtectData`, CurrentUser scope, app-specific entropy).
//! On other platforms every call returns `Err(Unsupported)`.

use thiserror::Error;

#[derive(Debug, Error, Clone, PartialEq, Eq)]
pub enum DpapiError {
    #[error("DPAPI is only available on Windows")]
    Unsupported,
    #[error("DPAPI call failed (Win32 error {0})")]
    Failed(u32),
}

#[cfg(windows)]
mod imp {
    use super::DpapiError;
    use windows_sys::Win32::Foundation::{GetLastError, LocalFree};
    use windows_sys::Win32::Security::Cryptography::{
        CRYPT_INTEGER_BLOB, CRYPTPROTECT_UI_FORBIDDEN, CryptProtectData, CryptUnprotectData,
    };

    fn blob(data: &[u8]) -> CRYPT_INTEGER_BLOB {
        CRYPT_INTEGER_BLOB {
            cbData: data.len() as u32,
            pbData: data.as_ptr() as *mut u8,
        }
    }

    fn take(out: CRYPT_INTEGER_BLOB) -> Vec<u8> {
        // SAFETY: on success DPAPI returns a LocalAlloc'd buffer of cbData bytes that we own.
        unsafe {
            let v = std::slice::from_raw_parts(out.pbData, out.cbData as usize).to_vec();
            LocalFree(out.pbData as _);
            v
        }
    }

    pub fn protect(data: &[u8], entropy: &[u8]) -> Result<Vec<u8>, DpapiError> {
        let input = blob(data);
        let ent = blob(entropy);
        let mut out = CRYPT_INTEGER_BLOB {
            cbData: 0,
            pbData: std::ptr::null_mut(),
        };
        // SAFETY: all pointers are valid for the duration of the call; out is written by the API.
        let ok = unsafe {
            CryptProtectData(
                &input,
                std::ptr::null(),
                &ent,
                std::ptr::null(),
                std::ptr::null(),
                CRYPTPROTECT_UI_FORBIDDEN,
                &mut out,
            )
        };
        if ok == 0 {
            // SAFETY: trivial FFI call.
            return Err(DpapiError::Failed(unsafe { GetLastError() }));
        }
        Ok(take(out))
    }

    pub fn unprotect(data: &[u8], entropy: &[u8]) -> Result<Vec<u8>, DpapiError> {
        let input = blob(data);
        let ent = blob(entropy);
        let mut out = CRYPT_INTEGER_BLOB {
            cbData: 0,
            pbData: std::ptr::null_mut(),
        };
        // SAFETY: as above.
        let ok = unsafe {
            CryptUnprotectData(
                &input,
                std::ptr::null_mut(),
                &ent,
                std::ptr::null(),
                std::ptr::null(),
                CRYPTPROTECT_UI_FORBIDDEN,
                &mut out,
            )
        };
        if ok == 0 {
            // SAFETY: trivial FFI call.
            return Err(DpapiError::Failed(unsafe { GetLastError() }));
        }
        Ok(take(out))
    }
}

#[cfg(not(windows))]
mod imp {
    use super::DpapiError;
    pub fn protect(_: &[u8], _: &[u8]) -> Result<Vec<u8>, DpapiError> {
        Err(DpapiError::Unsupported)
    }
    pub fn unprotect(_: &[u8], _: &[u8]) -> Result<Vec<u8>, DpapiError> {
        Err(DpapiError::Unsupported)
    }
}

pub use imp::{protect, unprotect};

#[cfg(all(test, windows))]
mod tests {
    #[test]
    fn roundtrip_and_entropy_bound() {
        let blob = super::protect(b"secret", b"bb-entropy").unwrap();
        assert_ne!(&blob[..], b"secret");
        assert_eq!(super::unprotect(&blob, b"bb-entropy").unwrap(), b"secret");
        assert!(super::unprotect(&blob, b"other-entropy").is_err());
    }
}
