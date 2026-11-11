//! Minimal 3.3.5a (build 12340) logon client: AUTH_LOGON_CHALLENGE → AUTH_LOGON_PROOF → REALM_LIST, as parsed by
//! the core's `AuthSession.cpp` (`sAuthLogonChallenge_C`, `sAuthLogonProof_C`, `sAuthLogonProof_S`,
//! `RealmListCallback`). Test tooling only: it proves that an account bb-api wrote is accepted by the real authserver.

use crate::{client_proof, upper_only_latin, EphemeralKey, Salt};
use std::io::{self, Read, Write};
use std::net::TcpStream;
use std::time::Duration;
use zeroize::Zeroizing;

const AUTH_LOGON_CHALLENGE: u8 = 0x00;
const AUTH_LOGON_PROOF: u8 = 0x01;
const REALM_LIST: u8 = 0x10;

/// Result of a logon attempt.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum LogonOutcome {
    /// Proof accepted, server M2 matched ours; realm names from REALM_LIST.
    Success { realms: Vec<String>, account_flags: u32 },
    /// The challenge was refused with this `AuthResult` code (e.g. 0x04 unknown account, 0x03 banned).
    ChallengeRefused(u8),
    /// The proof was refused with this `AuthResult` code (0x04 = wrong password).
    ProofRefused(u8),
    /// The server accepted the proof but its M2 did not match (would mean a broken SRP6 implementation).
    BadServerProof,
}

fn read_exact(s: &mut TcpStream, n: usize) -> io::Result<Vec<u8>> {
    let mut b = vec![0u8; n];
    s.read_exact(&mut b)?;
    Ok(b)
}

fn read_u8(s: &mut TcpStream) -> io::Result<u8> {
    Ok(read_exact(s, 1)?[0])
}

/// Log in to an authserver at `addr` (e.g. `127.0.0.1:3724`) with build 12340.
pub fn logon(addr: &str, account: &str, password: &str, timeout: Duration) -> io::Result<LogonOutcome> {
    let user = upper_only_latin(account);
    let pass = Zeroizing::new(upper_only_latin(password));
    let mut s = TcpStream::connect(addr)?;
    s.set_read_timeout(Some(timeout))?;
    s.set_write_timeout(Some(timeout))?;

    // sAuthLogonChallenge_C
    let i = user.as_bytes();
    let mut pkt = Vec::with_capacity(34 + i.len());
    pkt.push(AUTH_LOGON_CHALLENGE);
    pkt.push(0x08); // protocol version byte the stock 3.3.5a client sends ("error")
    pkt.extend_from_slice(&((30 + i.len()) as u16).to_le_bytes());
    pkt.extend_from_slice(b"WoW\0");
    pkt.extend_from_slice(&[3, 3, 5]);
    pkt.extend_from_slice(&12340u16.to_le_bytes());
    pkt.extend_from_slice(b"68x\0"); // "x86" reversed
    pkt.extend_from_slice(b"niW\0"); // "Win" reversed
    pkt.extend_from_slice(b"SUne"); // "enUS" reversed
    pkt.extend_from_slice(&0u32.to_le_bytes()); // timezone bias
    pkt.extend_from_slice(&[127, 0, 0, 1]);
    pkt.push(i.len() as u8);
    pkt.extend_from_slice(i);
    s.write_all(&pkt)?;

    let hdr = read_exact(&mut s, 3)?;
    if hdr[0] != AUTH_LOGON_CHALLENGE {
        return Err(io::Error::new(io::ErrorKind::InvalidData, "unexpected challenge reply"));
    }
    if hdr[2] != 0 {
        return Ok(LogonOutcome::ChallengeRefused(hdr[2]));
    }
    let big_b: EphemeralKey = read_exact(&mut s, 32)?.try_into().unwrap();
    let g_len = read_u8(&mut s)? as usize;
    let g = read_exact(&mut s, g_len)?;
    let n_len = read_u8(&mut s)? as usize;
    let n = read_exact(&mut s, n_len)?;
    let salt: Salt = read_exact(&mut s, 32)?.try_into().unwrap();
    let _version_challenge = read_exact(&mut s, 16)?;
    let security_flags = read_u8(&mut s)?;
    if security_flags & 0x01 != 0 {
        read_exact(&mut s, 4 + 16)?;
    }
    if security_flags & 0x02 != 0 {
        read_exact(&mut s, 4 + 8)?;
    }
    if security_flags & 0x04 != 0 {
        return Err(io::Error::new(io::ErrorKind::Unsupported, "account requires a TOTP token"));
    }

    let proof = client_proof(&user, &pass, &big_b, &g, &n, &salt);
    // sAuthLogonProof_C
    let mut p = Vec::with_capacity(75);
    p.push(AUTH_LOGON_PROOF);
    p.extend_from_slice(&proof.a);
    p.extend_from_slice(&proof.m1);
    p.extend_from_slice(&[0u8; 20]); // crc_hash: ignored unless StrictVersionCheck = 1
    p.push(0); // number_of_keys
    p.push(0); // securityFlags
    s.write_all(&p)?;

    let ph = read_exact(&mut s, 2)?;
    if ph[0] != AUTH_LOGON_PROOF {
        return Err(io::Error::new(io::ErrorKind::InvalidData, "unexpected proof reply"));
    }
    if ph[1] != 0 {
        return Ok(LogonOutcome::ProofRefused(ph[1]));
    }
    // sAuthLogonProof_S (after cmd + error): M2[20], AccountFlags u32, SurveyId u32, LoginFlags u16
    let rest = read_exact(&mut s, 20 + 4 + 4 + 2)?;
    if rest[..20] != proof.expected_m2 {
        return Ok(LogonOutcome::BadServerProof);
    }
    let account_flags = u32::from_le_bytes(rest[20..24].try_into().unwrap());

    s.write_all(&[REALM_LIST, 0, 0, 0, 0])?;
    let rh = read_exact(&mut s, 3)?;
    if rh[0] != REALM_LIST {
        return Err(io::Error::new(io::ErrorKind::InvalidData, "unexpected realm list reply"));
    }
    let size = u16::from_le_bytes([rh[1], rh[2]]) as usize;
    let body = read_exact(&mut s, size)?;
    Ok(LogonOutcome::Success {
        realms: parse_realm_names(&body),
        account_flags,
    })
}

/// Names from a post-BC REALM_LIST body (u32 0, u16 count, realms…).
fn parse_realm_names(b: &[u8]) -> Vec<String> {
    let mut out = Vec::new();
    if b.len() < 6 {
        return out;
    }
    let count = u16::from_le_bytes([b[4], b[5]]) as usize;
    let mut p = 6usize;
    let cstr = |p: &mut usize| -> Option<String> {
        let start = *p;
        let end = start + b.get(start..)?.iter().position(|&c| c == 0)?;
        *p = end + 1;
        Some(String::from_utf8_lossy(&b[start..end]).into_owned())
    };
    for _ in 0..count {
        if p + 3 > b.len() {
            break;
        }
        let flag = b[p + 2];
        p += 3; // type, locked, flag
        let Some(name) = cstr(&mut p) else { break };
        if cstr(&mut p).is_none() {
            break;
        }
        p += 4 + 1 + 1 + 1; // population f32, numchars, timezone, realm id
        if flag & 0x04 != 0 {
            p += 5; // REALM_FLAG_SPECIFYBUILD: major, minor, bugfix, build u16
        }
        out.push(name);
    }
    out
}

#[cfg(test)]
mod tests {
    #[test]
    fn parses_a_realm_list_body() {
        let mut b = vec![0, 0, 0, 0, 1, 0];
        b.extend_from_slice(&[1, 0, 0]);
        b.extend_from_slice(b"Bronzebeard - Warcraft Reborn\x00");
        b.extend_from_slice(b"127.0.0.1:8085\x00");
        b.extend_from_slice(&[0, 0, 0, 0, 0, 1, 1]);
        b.extend_from_slice(&[0x10, 0]);
        assert_eq!(super::parse_realm_names(&b), vec!["Bronzebeard - Warcraft Reborn".to_string()]);
    }
}
