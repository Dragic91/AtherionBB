// Parser for docs/feature-inventory.md (WEBSITE §4.3 step 1). Pure: takes the markdown text, returns rows + errors.
export const STATUSES = ['UNTESTED', 'LOADS', 'AUTO-VERIFIED', 'VERIFIED', 'NEEDS-HUMAN', 'MISSING', 'PARTIAL', 'N/A-BB'] as const;
export type Status = (typeof STATUSES)[number] | 'UNKNOWN';

export interface InventoryRow { id: string; section: string; feature: string; status: Status; rawStatus: string; evidence: string; line: number }
export interface ParseResult { rows: InventoryRow[]; errors: string[] }

/** Sections that feed feature pages (§4.3: A–G and M; Z = client tooling, never a page). */
export const PAGE_SECTIONS = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'M'];

const clean = (s: string) => s.replace(/`/g, '').replace(/\*\*/g, '').trim();

function splitRow(line: string): string[] {
  // "| a | b |" → ["a","b"]; escaped pipes (\|) stay inside the cell.
  const inner = line.trim().replace(/^\|/, '').replace(/\|$/, '');
  return inner.split(/(?<!\\)\|/).map((c) => c.replace(/\\\|/g, '|').trim());
}

export function normaliseStatus(raw: string): Status {
  const s = clean(raw).toUpperCase();
  return (STATUSES as readonly string[]).includes(s) ? (s as Status) : 'UNKNOWN';
}

/** Expand "M01–M06", "M01-M06", "A01, A02", "A01/A02" into single IDs. */
export function expandIds(cell: string): string[] {
  const out: string[] = [];
  for (const part of clean(cell).split(/[,/]/).map((p) => p.trim()).filter(Boolean)) {
    const range = /^([A-Z])(\d{2})\s*[–-]\s*([A-Z])?(\d{2})$/.exec(part);
    if (range) {
      const [, l, a, l2, b] = range;
      if (l2 && l2 !== l) { out.push(part); continue; }
      for (let i = Number(a); i <= Number(b); i++) out.push(`${l}${String(i).padStart(2, '0')}`);
    } else out.push(part);
  }
  return out;
}

export function parseInventory(md: string): ParseResult {
  const rows: InventoryRow[] = [];
  const errors: string[] = [];
  const lines = md.split(/\r?\n/);
  let section = '';
  let header: string[] | null = null;
  let sawSeparator = false;
  lines.forEach((line, i) => {
    const h = /^##\s+([A-Z])\.\s/.exec(line);
    if (h) { section = h[1]; header = null; sawSeparator = false; return; }
    if (!line.trim().startsWith('|')) { header = null; sawSeparator = false; return; }
    const cells = splitRow(line);
    if (!header) { header = cells.map((c) => clean(c).toLowerCase()); return; }
    if (!sawSeparator && cells.every((c) => /^:?-{3,}:?$/.test(c))) { sawSeparator = true; return; }
    if (!PAGE_SECTIONS.includes(section) && section !== 'Z') return;
    const hdr: string[] = header;
    const col = (name: string) => hdr.indexOf(name);
    const iId = col('id');
    const iStatus = col('status');
    const iEvidence = col('evidence');
    const iFeature = col('feature') >= 0 ? col('feature') : col('map(s)');
    if (iId < 0 || iStatus < 0 || iEvidence < 0) { errors.push(`line ${i + 1}: table without ID/Status/Evidence columns`); return; }
    if (cells.length !== hdr.length) { errors.push(`line ${i + 1}: expected ${hdr.length} cells, found ${cells.length}`); return; }
    const ids = expandIds(cells[iId]);
    if (!ids.length || ids.some((id) => !/^[A-Z]\d{2}$/.test(id))) { errors.push(`line ${i + 1}: bad ID cell "${cells[iId]}"`); return; }
    const status = normaliseStatus(cells[iStatus]);
    if (status === 'UNKNOWN') errors.push(`line ${i + 1}: unknown status "${cells[iStatus]}" (treated as blocked)`);
    for (const id of ids) {
      if (rows.some((r) => r.id === id)) { errors.push(`line ${i + 1}: duplicate ID ${id}`); continue; }
      rows.push({ id, section, feature: clean(cells[iFeature] ?? ''), status, rawStatus: clean(cells[iStatus]), evidence: cells[iEvidence].trim(), line: i + 1 });
    }
  });
  return { rows, errors };
}
