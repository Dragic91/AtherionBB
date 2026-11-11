// Build output folder and the client-art flag, shared by astro.config.mjs and scripts/postbuild.ts (D-032/D-033b).
// PRIVATE_ART=1 builds include the gitignored public/client-art (real WoW/Ascension art from the owner's client) and go to
// dist-private/ unless BB_OUT_DIR says otherwise, so dist/ (and dist-public/, dist-staging/) never hold client art.
export const truthy = (v) => v !== undefined && ['1', 'true', 'yes', 'on'].includes(String(v).toLowerCase());
export const privateArt = (env = process.env) => truthy(env.PRIVATE_ART);
export const outDir = (env = process.env) => env.BB_OUT_DIR ?? (privateArt(env) ? 'dist-private' : 'dist');
/** Refuse a build that would publish client art (public builds, D-033b). */
export function assertArtAllowed(env = process.env) {
  if (privateArt(env) && truthy(env.PUBLIC_MODE)) throw new Error('PRIVATE_ART=1 cannot be combined with PUBLIC_MODE=1: client art is never public (D-032/D-033b)');
}
