import type { APIRoute } from 'astro';
import { newsPosts, newsUrl, publishedFeatures } from '../lib/content.ts';
import { CLASSES } from '../lib/classes.ts';

// Static search index (features + news + classes) for the 404 search box and future site search.
export const GET: APIRoute = async () => {
  const features = (await publishedFeatures()).map((f) => ({ title: f.data.title, url: `/features/${f.data.slug}/`, text: f.data.summary }));
  const news = (await newsPosts()).map((n) => ({ title: n.data.title, url: newsUrl(n), text: n.data.summary }));
  const classes = CLASSES.map((c) => ({ title: c.name, url: `/classes/${c.slug}/`, text: `${c.roles.join(', ')}. ${c.intro}` }));
  return new Response(JSON.stringify([...features, ...news, ...classes]), { headers: { 'Content-Type': 'application/json; charset=utf-8' } });
};
