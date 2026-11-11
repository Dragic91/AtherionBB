// The proof gate (WEBSITE §4.3 step 2). Pure: file/decision existence is injected so tests can use fixtures.
import type { InventoryRow, Status } from './inventory.ts';

export const PROVEN: Status[] = ['VERIFIED', 'AUTO-VERIFIED'];
export const NEVER_PAGE: Status[] = ['N/A-BB', 'MISSING'];

export interface GateEnv {
  rows: Map<string, InventoryRow>;
  evidenceExists: (relPath: string) => boolean; // path relative to docs/evidence/
  decisionExists: (id: string) => boolean; // e.g. "D-020"
}

export interface ProofEntry { id: string; status: Status; evidence: string; refs: string[] }
export interface GateResult { publish: boolean; reasons: string[]; fatal: string[]; proof: ProofEntry[] }

/** File-like references in an evidence cell: `docs/evidence/x.txt`, `evidence/x.txt`, `x.txt`, `systems/A01.md`. */
export function evidenceRefs(cell: string): { files: string[]; decisions: string[] } {
  const text = cell.replace(/`/g, '');
  const files = [...text.matchAll(/[\w.\-/]+\.(?:txt|md|tsv|csv|json|log|png|jpg|jpeg|webp)\b/gi)].map((x) => x[0]);
  const decisions = [...text.matchAll(/\bD-\d{3}[a-z]?\b/g)].map((x) => x[0]);
  return { files, decisions };
}

export function normaliseEvidencePath(p: string): string {
  return p.replace(/^\.?\//, '').replace(/^docs\/evidence\//, '').replace(/^evidence\//, '');
}

/**
 * Gate one feature page. publish = every ID is VERIFIED/AUTO-VERIFIED with an evidence cell that references an
 * existing docs/evidence/ file or a recorded decision. fatal = the content file itself is invalid (unknown ID, or a
 * N/A-BB / MISSING row, which never gets a page) → the build fails.
 */
export function gate(ids: string[], env: GateEnv): GateResult {
  const reasons: string[] = [];
  const fatal: string[] = [];
  const proof: ProofEntry[] = [];
  if (!ids.length) fatal.push('inventory[] is empty');
  for (const id of ids) {
    const row = env.rows.get(id);
    if (!row) { fatal.push(`${id} does not exist in docs/feature-inventory.md`); continue; }
    if (NEVER_PAGE.includes(row.status)) { fatal.push(`${id} status ${row.status} never gets a page`); continue; }
    const { files, decisions } = evidenceRefs(row.evidence);
    const okFiles = files.map(normaliseEvidencePath).filter((f) => env.evidenceExists(f));
    const okDecisions = decisions.filter((d) => env.decisionExists(d));
    proof.push({ id, status: row.status, evidence: row.evidence, refs: [...okFiles, ...okDecisions] });
    if (!PROVEN.includes(row.status)) { reasons.push(`${id} status ${row.status}`); continue; }
    if (!row.evidence.trim()) { reasons.push(`${id} evidence cell empty`); continue; }
    if (!okFiles.length && !okDecisions.length) reasons.push(`${id} evidence "${row.evidence}" references no existing docs/evidence/ file or decision`);
  }
  return { publish: reasons.length === 0 && fatal.length === 0, reasons, fatal, proof };
}

/** Candidate classification for the build report: N/A-BB / MISSING are "blocked", not fatal (no file to reject). */
export function classifyCandidate(ids: string[], env: GateEnv): GateResult {
  const r = gate(ids, env);
  return { ...r, reasons: [...r.fatal, ...r.reasons], fatal: [], publish: r.publish };
}

export type BuildMode = 'production' | 'staging' | 'dev';

/** What happens to a content page in a given build mode (§4.3: production omits, staging/dev show a banner + noindex). */
export function pageDisposition(result: GateResult, mode: BuildMode): 'publish' | 'banner' | 'omit' {
  if (result.publish) return 'publish';
  return mode === 'production' ? 'omit' : 'banner';
}
