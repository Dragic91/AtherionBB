// Collection helpers used by pages. Feature visibility comes only from the generated gate (scripts/inventory.ts).
import { getCollection, type CollectionEntry } from 'astro:content';
import gateData from '../generated/gate.json' with { type: 'json' };
import inventoryData from '../generated/inventory.json' with { type: 'json' };
import { CANDIDATES } from './feature-map.ts';

export type Disposition = 'publish' | 'banner' | 'omit';
export interface GateContent { file: string; slug: string; inventory: string[]; draft: boolean; disposition: Disposition; reasons: string[]; proof: Array<{ id: string; status: string; evidence: string; refs: string[] }> }

export const gate = gateData as unknown as { mode: string; content: GateContent[]; candidates: Array<{ slug: string; published: boolean; reasons: string[] }> };
export const inventory = inventoryData as unknown as {
  sha256: string; date: string; mode: string;
  counts: { rows: number; proven: number; candidates: number; published: number; byStatus: Record<string, number> };
};

export function gateFor(slug: string): GateContent | undefined {
  return gate.content.find((c) => c.slug === slug);
}

/** Feature entries that get a page in this build (publish, or banner in staging/dev). */
export async function builtFeatures(): Promise<Array<CollectionEntry<'features'> & { gate: GateContent }>> {
  const all = await getCollection('features');
  return all
    .map((e) => ({ ...e, gate: gateFor(e.data.slug)! }))
    .filter((e) => e.gate && e.gate.disposition !== 'omit')
    .sort((a, b) => a.data.category.localeCompare(b.data.category) || a.data.order - b.data.order || a.data.title.localeCompare(b.data.title));
}

/** Only features that passed the gate (what the catalog, sitemap, search and related lists may show publicly). */
export async function publishedFeatures() {
  return (await builtFeatures()).filter((e) => e.gate.disposition === 'publish');
}

export const publishedCount = () => gate.candidates.filter((c) => c.published).length;
export const candidateCount = () => CANDIDATES.length;

export async function newsPosts() {
  const all = await getCollection('news', (e) => !e.data.draft);
  return all.sort((a, b) => Date.parse(b.data.date) - Date.parse(a.data.date));
}

export const newsUrl = (e: CollectionEntry<'news'>) => `/news/${e.data.date.slice(0, 4)}/${e.data.slug}/`;
export const featureUrl = (slug: string) => `/features/${slug}/`;

export function readingMinutes(text: string): number {
  return Math.max(1, Math.round(text.split(/\s+/).filter(Boolean).length / 220));
}

export function timelineSortKey(d: CollectionEntry<'timeline'>['data']): string {
  if (d.sortDate) return d.sortDate;
  if (!d.date) return '9999-12-31';
  return d.date.length === 7 ? `${d.date}-15` : d.date.length === 4 ? `${d.date}-07-01` : d.date;
}

export async function timelineItems() {
  const all = await getCollection('timeline', (e) => !e.data.draft);
  return all.sort((a, b) => timelineSortKey(a.data).localeCompare(timelineSortKey(b.data)) || (a.data.plan ?? '').localeCompare(b.data.plan ?? '', 'en', { numeric: true }) || a.id.localeCompare(b.id));
}

export function timelineDateLabel(d: CollectionEntry<'timeline'>['data']): string {
  if (d.dateLabel) return d.dateLabel;
  if (!d.date) return 'Next';
  const [y, m, day] = d.date.split('-').map(Number);
  if (day) return new Intl.DateTimeFormat('en', { timeZone: 'UTC', day: 'numeric', month: 'long', year: 'numeric' }).format(Date.UTC(y, m - 1, day));
  if (m) return new Intl.DateTimeFormat('en', { timeZone: 'UTC', month: 'long', year: 'numeric' }).format(Date.UTC(y, m - 1, 1));
  return String(y);
}
