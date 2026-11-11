# Asset provenance (WEBSITE §1.4.2, §3.10)

Every file the website ships that is not code written for this project is listed here. Rule for every build that can be
published (default, staging, `PUBLIC_MODE`): original art only, no Blizzard / Warcraft / Project Ascension / Conquest of
AzerothCore logos, icons, fonts, screenshots, textures, crests, maps or login-screen art; no text copied from them. The
only exception is the private client art below (D-032/D-033b), which never reaches such a build. P18.4 T-ART checks that
every file in `dist/` has an entry.

## Fonts (self-hosted, no CDN at runtime)

Copied at build time by `scripts/copy-fonts.ts` from pinned npm packages into `public/fonts/` (Latin + Latin-Ext WOFF2
subsets only). Licence files are copied next to them (`public/fonts/OFL-*.txt`) and served with the site.

P18.2b follows the owner's website reference (grimfallwow.com). Its rendered pages use Friz Quadrata, Morpheus and Georgia
(commercial / Blizzard-owned / system fonts, read from the computed styles on 2026-11-11); none of them is shipped. We use
the closest SIL OFL fonts instead. Body and nav text use system font stacks, as the reference does (no file shipped).

| Family | Weights | Stands in for | Source package (exact version) | Licence | Upstream |
|---|---|---|---|---|---|
| Marcellus | 400 | Friz Quadrata (section and news headings) | `@fontsource/marcellus@5.3.0` | SIL OFL 1.1 | Astigmatic (Brian J. Bonislawsky) |
| Gelasio | 700 | Georgia bold (home headline, timeline cards); metric-compatible | `@fontsource/gelasio@5.3.0` | SIL OFL 1.1 | Eben Sorkin |
| Cinzel Decorative | 700 | Morpheus (features hub title only) | `@fontsource/cinzel-decorative@5.3.0` | SIL OFL 1.1 | Natanael Gama, Cinzel Project Authors |
| JetBrains Mono | 400 | – (code, realmlist line) | `@fontsource/jetbrains-mono@5.3.0` | SIL OFL 1.1 | JetBrains |

## Original art (made for this project)

| Asset | File | Notes |
|---|---|---|
| Mark + wordmark | `src/components/Wordmark.astro`, `public/favicon.svg` | bronze disc with two white peaks (the project-owned launcher mark from `launcher/ui-v3`) in a thin gold ring; "Bronzebeard / Warcraft Reborn" set in Marcellus. No third-party logo. |

The hand-drawn SVG hero, category emblems, rune knot and sealed-door illustrations and the W1/W2/W3 design mocks were
removed in P18.2b. Neutral dark surfaces stand in wherever client art is not available (no stock photos).

## Icons

`src/components/Icon.astro` holds the path data of 18 icons copied from **Lucide 1.61.0** (ISC licence, lucide.dev; the
same version `launcher/ui-v3` uses). No brand logos: the Discord button uses a generic chat icon. Game icons appear only as
client art (below).

## Client art (D-032 / D-033b): never committed, never public

Real WoW/Ascension images (loading screens, the Bronzebeard realm-card art, class crests, item and zone icons), converted
from the owner's own client by `launcher/tools/extract-client-art.py` with `launcher/tools/client-art.list`. They live only
in the **gitignored** `public/client-art/` (`npm run art` copies the launcher's extracted set; `manifest.json` records the
MPQ source of each file). `src/lib/art.ts` uses them only in `astro dev` (BB_BUILD=dev) and in explicit `PRIVATE_ART=1`
builds (output `dist-private/`, noindex, a "never publish" banner; refused together with `PUBLIC_MODE`). Every other build
deletes `<outDir>/client-art` (integration in `astro.config.mjs`), renders neutral surfaces, and `scripts/postbuild.ts` plus
`tests/unit/build.test.ts` assert that `dist/` has no client-art file or reference. Screenshots that show client art
(`screenshots/*.png`) are gitignored as well.

## Text

Feature, timeline and news text is written by us from `refs/bronzebeard-live/` research (paraphrased; sources in each
content file's front-matter). Rules, FAQ, Discord, Bug report and Privacy text are working drafts written for this
project; Legal notice text is owner-supplied in P17.6.

## Mock API fixtures

Character, guild, item and account names in `dev/mock-api/fixtures.mjs` are invented for this project. No real player
data and no game data are used.
