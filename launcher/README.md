# launcher/ — our own Bronzebeard launcher + patcher (plan P16)

Status: **spec written** (`docs/systems/LAUNCHER.md`, P16.1). No code yet; P16.2 starts with the stack + design D-entries.

- Behaviour reference: `refs/coa-launcher-analysis.md` (study of the CoA launcher v0.7.6). Ours is an independent,
  unique Bronzebeard design and better than CoA's on every row of the spec's comparison table.
- Stack (spec recommendation): Tauri 2 — Rust update engine in `launcher/crates/` (shared with the publisher), web UI.
- Boundary (D-010, D-011): the launcher can install and update the **full client on the owner's own PCs** from the
  **private** feed (LAN / Tailscale + token). Every release file carries an `origin` tag (`own` / `client` /
  `thirdparty`); a public feed may only carry `own` files, and the publisher refuses anything else in `--public` mode.
- Client binaries may be patched by us (D-012); patches ship as signed, versioned releases with rollback.
