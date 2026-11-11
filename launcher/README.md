# launcher/ — our own Bronzebeard launcher (plan P16)

Status: **not started.** Nothing here is built or proven yet.

- Behaviour reference: `refs/coa-launcher-analysis.md` (read-only study of the CoA launcher v0.7.6) and
  `refs/client-facts.md` § "CoA launcher".
- Spec goes to `docs/systems/LAUNCHER.md` (P16.1); stack decision is a D-entry (P16.2, default Tauri 2).
- Hard boundary: the launcher never hosts, ships or redistributes the client or any Ascension/Blizzard archive.
  It only distributes our own files (addons, configs, patch data we authored, launcher updates).
