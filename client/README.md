# client/

PowerShell tooling for the Ascension 3.3.5a client (build 12340) on Windows. Run the scripts with
`powershell -ExecutionPolicy Bypass -File <script>`.

The client itself never enters this repo. It lives in:
- `E:\Bronzebeard\game\client` — the **pristine** snapshot (server data is extracted from this one)
- `E:\Bronzebeard\game\client-hd` — a copy with the Ultra-HD pack (`robocopy E:\Bronzebeard\game\client E:\Bronzebeard\game\client-hd /MIR`)

| Script | Does |
|---|---|
| `01-snapshot-client.ps1 -Source <existing client>` | freeze the pristine copy + `manifests/pristine-manifest.csv` |
| `02-configure-client.ps1 [-RealmAddress]` | realmlist.wtf for every locale; clears cached realm from Config.wtf |
| `03-verify-client.ps1 [-Mpqcli]` | `CLIENT VERIFY: PASSED`/`FAILED (n)` |
| `04-install-ultra-hd.ps1 -PackDir … [-Mpqcli] / -Restore` | reversible Ultra-HD install; refuses DBC overrides |
| `05-apply-ultra-cvars.ps1 [-Restore]` | merges `config/Config.ultra.wtf` |

The client has no official source any more (Ascension shut down on 2026-09-04). See `refs/client-facts.md`.
Always start `Ascension.exe` directly. Never use the old launcher with these folders.
