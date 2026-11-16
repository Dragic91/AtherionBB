// Indexable routes (WEBSITE §2.2 "Indexable" column) — the single list behind sitemap.xml and the e2e page sweep.
import { DATABASE_ENABLED, DISCORD_URL, PUBLIC_MODE } from './config.ts';
import { CLASSES } from './classes.ts';
import { newsPosts, newsUrl, publishedFeatures } from './content.ts';

export const STATIC_INDEXABLE = ['/', '/features/', '/news/', '/connect/', '/status/', '/armory/', '/account/login/', '/rules/', '/faq/', '/bugs/', '/support/', '/legal/', '/terms/', '/privacy/', '/refunds/'];
export const PUBLIC_ONLY = ['/download/', '/account/register/'];
/** Never in the sitemap; robots.txt disallows the first four prefixes. */
export const NOINDEX_PREFIXES = ['/account/', '/armory/character/', '/armory/guild/', '/api/'];

export async function indexableRoutes(): Promise<string[]> {
  const posts = await newsPosts();
  const pages = Math.ceil(posts.length / 12);
  return [
    ...STATIC_INDEXABLE,
    ...(PUBLIC_MODE ? PUBLIC_ONLY : []),
    '/classes/', ...CLASSES.map((c) => `/classes/${c.slug}/`),
    ...(DATABASE_ENABLED ? ['/database/'] : []),
    ...(DISCORD_URL ? ['/discord/'] : []),
    ...(await publishedFeatures()).map((f) => `/features/${f.data.slug}/`),
    ...posts.map(newsUrl),
    ...Array.from({ length: Math.max(0, pages - 1) }, (_, i) => `/news/page/${i + 2}/`),
  ];
}
