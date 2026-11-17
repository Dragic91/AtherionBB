//! Taskbar progress of client updates/repairs (green fill, yellow paused, red failed) and a flash when an op ends
//! while the window is in the background.

use std::sync::atomic::{AtomicU64, Ordering};
use tauri::window::{ProgressBarState, ProgressBarStatus};
use tauri::{AppHandle, Manager, UserAttentionType};

static LAST: AtomicU64 = AtomicU64::new(u64::MAX);

fn set(app: &AppHandle, status: ProgressBarStatus, progress: Option<u64>) {
    if let Some(w) = app.get_webview_window("main") {
        let _ = w.set_progress_bar(ProgressBarState {
            status: Some(status),
            progress,
        });
    }
}

pub fn percent(done: u64, total: u64) -> Option<u64> {
    (total > 0).then(|| (u128::from(done) * 100 / u128::from(total)).min(100) as u64)
}

pub fn started(app: &AppHandle) {
    LAST.store(101, Ordering::Relaxed);
    set(app, ProgressBarStatus::Indeterminate, None);
}

pub fn progress(app: &AppHandle, done: u64, total: u64) {
    let key = percent(done, total).unwrap_or(101);
    if LAST.swap(key, Ordering::Relaxed) == key {
        return;
    }
    match percent(done, total) {
        Some(p) => set(app, ProgressBarStatus::Normal, Some(p)),
        None => set(app, ProgressBarStatus::Indeterminate, None),
    }
}

pub fn ended(app: &AppHandle, outcome: Outcome) {
    LAST.store(u64::MAX, Ordering::Relaxed);
    match outcome {
        Outcome::Done => set(app, ProgressBarStatus::None, None),
        Outcome::Paused => set(app, ProgressBarStatus::Paused, None),
        Outcome::Failed => set(app, ProgressBarStatus::Error, Some(100)),
    }
    if let Some(w) = app
        .get_webview_window("main")
        .filter(|w| !w.is_focused().unwrap_or(true))
    {
        let _ = w.request_user_attention(Some(UserAttentionType::Informational));
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Outcome {
    Done,
    Paused,
    Failed,
}

#[cfg(test)]
mod tests {
    use super::percent;

    #[test]
    fn percent_is_clamped_and_unknown_without_total() {
        assert_eq!(percent(0, 0), None);
        assert_eq!(percent(50, 200), Some(25));
        assert_eq!(percent(300, 200), Some(100));
        assert_eq!(percent(u64::MAX, u64::MAX), Some(100));
    }
}
