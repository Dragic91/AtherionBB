Optional per-module overrides. A file named `<module>.overrides.conf` here is applied by
`40-configure.sh` to `<install>/etc/modules/<module>.conf`, using the same base name as the installed
`.conf.dist`. For example, `mod-coa-challenges.overrides.conf` applies to `mod-coa-challenges.conf`.

Shared, not per realm. Per-realm keys belong in `../realm.conf`.
