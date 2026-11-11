import rss from '@astrojs/rss';
import type { APIRoute } from 'astro';
import { feedItems } from '../../lib/feeds.ts';
import { SITE_URL } from '../../lib/config.ts';

export const GET: APIRoute = async () => {
  const items = await feedItems();
  return rss({
    title: 'Bronzebeard news',
    description: 'News from the Bronzebeard restoration.',
    site: SITE_URL,
    trailingSlash: true,
    items: items.map((i) => ({ title: i.title, link: i.url, pubDate: new Date(i.date), description: i.summary, content: i.html, categories: [i.category], author: i.author })),
    customData: '<language>en</language>',
  });
};
