// Launcher news export (WEBSITE §4.4 → LAUNCHER §2.5): {schema:1, items:[{id, date, category, title, body, url}]}.
export interface NewsFrontMatter { title: string; slug: string; date: string; category: string; launcher?: boolean; draft?: boolean }
export interface LauncherNewsItem { id: string; date: string; category: 'release' | 'maintenance' | 'news'; title: string; body: string; url: string }
export interface LauncherNews { schema: 1; items: LauncherNewsItem[] }

export function mapCategory(c: string): LauncherNewsItem['category'] {
  return c === 'release' || c === 'maintenance' ? c : 'news';
}

const attr = (tag: string, name: string) => new RegExp(`${name}\\s*=\\s*"([^"]*)"`).exec(tag)?.[1];

/** Flatten our MDX components to the launcher's CommonMark subset (headings, emphasis, lists, links). */
export function toCommonMark(body: string, siteUrl: string): string {
  let s = body;
  s = s.replace(/<Callout[^>]*>([\s\S]*?)<\/Callout>/g, (_, inner: string) => `> ${inner.trim()}`);
  s = s.replace(/<Spoiler[^>]*>([\s\S]*?)<\/Spoiler>/g, (_, inner: string) => inner.trim());
  s = s.replace(/<Figure[^>]*\/>/g, (tag) => attr(tag, 'caption') ?? '');
  s = s.replace(/<Stat[^>]*\/>/g, (tag) => `**${attr(tag, 'label')}:** ${attr(tag, 'value')}`);
  s = s.replace(/<FeatureLink[^>]*>([\s\S]*?)<\/FeatureLink>/g, (tag, text: string) => `[${text.trim()}](${siteUrl}/features/${attr(tag, 'id')}/)`);
  s = s.replace(/<NewsLink[^>]*>([\s\S]*?)<\/NewsLink>/g, (tag, text: string) => `[${text.trim()}](${siteUrl}${attr(tag, 'href')})`);
  s = s.replace(/<\/?[A-Za-z][^>]*>/g, ''); // nothing else survives
  s = s.replace(/\]\((\/[^)]*)\)/g, (_, p: string) => `](${siteUrl}${p})`); // absolute https links only
  return s.replace(/\n{3,}/g, '\n\n').trim();
}

export function exportNews(posts: Array<{ data: NewsFrontMatter; body: string }>, siteUrl: string): LauncherNews {
  const items = posts
    .filter((p) => !p.data.draft && p.data.launcher !== false)
    .sort((a, b) => Date.parse(b.data.date) - Date.parse(a.data.date))
    .slice(0, 20)
    .map((p) => ({
      id: `${p.data.date.slice(0, 10)}-${p.data.slug}`,
      date: new Date(p.data.date).toISOString(),
      category: mapCategory(p.data.category),
      title: p.data.title,
      body: toCommonMark(p.body, siteUrl),
      url: `${siteUrl}/news/${p.data.date.slice(0, 4)}/${p.data.slug}/`,
    }));
  return { schema: 1, items };
}

/** Structural validation against LAUNCHER §2.5 (used by tests and the export step). */
export function validateLauncherNews(doc: unknown): string[] {
  const e: string[] = [];
  const d = doc as LauncherNews;
  if (!d || d.schema !== 1) e.push('schema must be 1');
  if (!Array.isArray(d?.items)) return [...e, 'items must be an array'];
  d.items.forEach((it, i) => {
    for (const k of ['id', 'date', 'category', 'title', 'body'] as const) if (typeof it[k] !== 'string' || !it[k]) e.push(`items[${i}].${k} missing`);
    if (!['release', 'maintenance', 'news'].includes(it.category)) e.push(`items[${i}].category invalid`);
    if (it.url !== undefined && !/^https:\/\//.test(it.url)) e.push(`items[${i}].url must be https`);
    if (/<[a-z]/i.test(it.body)) e.push(`items[${i}].body contains raw HTML`);
    if (/\]\((?!https:\/\/)/.test(it.body)) e.push(`items[${i}].body has a non-https link`);
    const keys = Object.keys(it).filter((k) => !['id', 'date', 'category', 'title', 'body', 'url'].includes(k));
    if (keys.length) e.push(`items[${i}] unknown keys ${keys.join(',')}`);
  });
  return e;
}
