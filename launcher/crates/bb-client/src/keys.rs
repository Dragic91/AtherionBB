//! Pinned public keys compiled into the binary (§3.4). Trust comes only from these pins.

/// `launcher/keys/feed-keys.pub.json` (feed / manifest / realm / news signatures).
pub const FEED_KEYS_JSON: &str = include_str!("../../../keys/feed-keys.pub.json");
/// `launcher/keys/updater-keys.pub.json` (launcher self-update, P16.6).
pub const UPDATER_KEYS_JSON: &str = include_str!("../../../keys/updater-keys.pub.json");

pub fn feed_keys() -> bb_sign::TrustedKeys {
    bb_sign::TrustedKeys::from_pub_json(FEED_KEYS_JSON.as_bytes()).expect("pinned feed keys parse")
}

#[cfg(test)]
mod tests {
    #[test]
    fn pinned_feed_key_present() {
        let k = super::feed_keys();
        assert!(!k.is_empty(), "feed-keys.pub.json pins no key");
        assert!(super::FEED_KEYS_JSON.contains("bb-feed-2026a"));
        assert!(super::UPDATER_KEYS_JSON.contains("bb-updater-2026a"));
    }
}
