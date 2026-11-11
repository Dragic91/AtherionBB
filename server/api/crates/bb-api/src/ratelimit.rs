//! In-memory sliding-window rate limits and login-failure tracking (WEBSITE §5.5). Keys are opaque strings
//! (IP prefixes or keyed hashes of account names / emails, see `Keys::rl_key`).

use std::collections::{HashMap, VecDeque};
use std::sync::Mutex;
use std::time::{Duration, Instant};

#[derive(Default)]
pub struct Limiter {
    hits: Mutex<HashMap<String, VecDeque<Instant>>>,
}

impl Limiter {
    /// Allow and record one hit if fewer than `limit` hits fall into `window`; else Err(seconds until a slot frees).
    pub fn check(&self, key: &str, limit: u32, window: Duration) -> Result<(), u64> {
        self.check_at(key, limit, window, Instant::now())
    }

    pub fn check_at(&self, key: &str, limit: u32, window: Duration, now: Instant) -> Result<(), u64> {
        let mut m = self.hits.lock().unwrap_or_else(|e| e.into_inner());
        let q = m.entry(key.to_string()).or_default();
        while q.front().is_some_and(|t| now.duration_since(*t) >= window) {
            q.pop_front();
        }
        if q.len() as u32 >= limit {
            // Retry-After = the whole window: a refused caller cools down for one full window (same answer as the
            // website mock and LAUNCHER §2.3: "retry in N s"); the sliding window may free a slot a little earlier.
            return Err(window.as_secs().max(1));
        }
        q.push_back(now);
        Ok(())
    }

    /// Check several (key, limit, window) rules; all must pass. Hits are recorded only if all pass.
    pub fn check_all(&self, rules: &[(&str, u32, Duration)]) -> Result<(), u64> {
        let now = Instant::now();
        let mut m = self.hits.lock().unwrap_or_else(|e| e.into_inner());
        let mut worst: Option<u64> = None;
        for (key, limit, window) in rules {
            let q = m.entry(key.to_string()).or_default();
            while q.front().is_some_and(|t| now.duration_since(*t) >= *window) {
                q.pop_front();
            }
            if q.len() as u32 >= *limit {
                let wait = window.as_secs().max(1);
                worst = Some(worst.map_or(wait, |w: u64| w.max(wait)));
            }
        }
        if let Some(w) = worst {
            return Err(w);
        }
        for (key, _, _) in rules {
            m.entry(key.to_string()).or_default().push_back(now);
        }
        Ok(())
    }

    /// Drop entries idle for longer than `max_window`.
    pub fn prune(&self, max_window: Duration) {
        let now = Instant::now();
        let mut m = self.hits.lock().unwrap_or_else(|e| e.into_inner());
        m.retain(|_, q| q.back().is_some_and(|t| now.duration_since(*t) < max_window));
    }

    pub fn clear(&self) {
        self.hits.lock().unwrap_or_else(|e| e.into_inner()).clear();
    }
}

#[derive(Clone, Copy)]
struct FailState {
    count: u32,
    last: Instant,
    locked_until: Option<Instant>,
}

/// Consecutive login failures per key; decays after `decay` without failures. After `lockout_after` failures the
/// key is locked for 1, 5, 15, then 60 minutes (exponential lockout, WEBSITE §5.5).
pub struct Failures {
    m: Mutex<HashMap<String, FailState>>,
    decay: Duration,
    lockout_after: u32,
}

const LOCK_STEPS: [u64; 4] = [60, 5 * 60, 15 * 60, 60 * 60];

impl Failures {
    pub fn new(decay: Duration, lockout_after: u32) -> Self {
        Self {
            m: Mutex::new(HashMap::new()),
            decay,
            lockout_after,
        }
    }

    pub fn count(&self, key: &str) -> u32 {
        let m = self.m.lock().unwrap_or_else(|e| e.into_inner());
        match m.get(key) {
            Some(s) if s.last.elapsed() < self.decay => s.count,
            _ => 0,
        }
    }

    /// Seconds left on a lockout, if any.
    pub fn locked_for(&self, key: &str) -> Option<u64> {
        let m = self.m.lock().unwrap_or_else(|e| e.into_inner());
        let until = m.get(key)?.locked_until?;
        let now = Instant::now();
        (until > now).then(|| (until - now).as_secs_f64().ceil() as u64)
    }

    pub fn record(&self, key: &str) -> u32 {
        let now = Instant::now();
        let mut m = self.m.lock().unwrap_or_else(|e| e.into_inner());
        let s = m.entry(key.to_string()).or_insert(FailState {
            count: 0,
            last: now,
            locked_until: None,
        });
        if now.duration_since(s.last) >= self.decay && s.locked_until.is_none_or(|u| u <= now) {
            s.count = 0;
        }
        s.count += 1;
        s.last = now;
        if s.count >= self.lockout_after {
            let step = ((s.count - self.lockout_after) as usize).min(LOCK_STEPS.len() - 1);
            s.locked_until = Some(now + Duration::from_secs(LOCK_STEPS[step]));
        }
        s.count
    }

    pub fn reset(&self, key: &str) {
        self.m.lock().unwrap_or_else(|e| e.into_inner()).remove(key);
    }

    pub fn prune(&self) {
        let now = Instant::now();
        let decay = self.decay;
        self.m
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .retain(|_, s| now.duration_since(s.last) < decay || s.locked_until.is_some_and(|u| u > now));
    }

    pub fn clear(&self) {
        self.m.lock().unwrap_or_else(|e| e.into_inner()).clear();
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sliding_window_allows_limit_then_reports_retry_after() {
        let l = Limiter::default();
        let w = Duration::from_secs(60);
        let t0 = Instant::now();
        for i in 0..5 {
            assert!(l.check_at("k", 5, w, t0 + Duration::from_millis(i * 10)).is_ok());
        }
        let r = l.check_at("k", 5, w, t0 + Duration::from_millis(100)).unwrap_err();
        assert_eq!(r, 60);
        assert!(l.check_at("other", 5, w, t0).is_ok());
        // the window slides: after the first hit expires one more is allowed
        assert!(l.check_at("k", 5, w, t0 + Duration::from_secs(60)).is_ok());
        assert!(l.check_at("k", 5, w, t0 + Duration::from_secs(60)).is_err());
    }

    #[test]
    fn check_all_records_only_when_every_rule_passes() {
        let l = Limiter::default();
        let w = Duration::from_secs(60);
        assert!(l.check_all(&[("ip", 1, w), ("acct", 5, w)]).is_ok());
        assert!(l.check_all(&[("ip", 1, w), ("acct", 5, w)]).is_err());
        // acct got exactly one hit (the refused call did not record)
        for _ in 0..4 {
            assert!(l.check("acct", 5, w).is_ok());
        }
        assert!(l.check("acct", 5, w).is_err());
    }

    #[test]
    fn failures_escalate_to_lockout_and_reset() {
        let f = Failures::new(Duration::from_secs(900), 3);
        assert_eq!(f.record("a"), 1);
        assert_eq!(f.record("a"), 2);
        assert!(f.locked_for("a").is_none());
        assert_eq!(f.record("a"), 3);
        let l1 = f.locked_for("a").unwrap();
        assert!((59..=60).contains(&l1));
        f.record("a");
        assert!(f.locked_for("a").unwrap() > 60 * 4);
        assert_eq!(f.count("a"), 4);
        f.reset("a");
        assert_eq!(f.count("a"), 0);
        assert!(f.locked_for("a").is_none());
    }
}
