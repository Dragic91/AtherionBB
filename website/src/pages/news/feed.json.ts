// JSON Feed 1.1 (https://www.jsonfeed.org/version/1.1/), last 20 posts, full text.
import type { APIRoute } from 'astro';
import { feedItems } from '../../lib/feeds.ts';
import { SITE_URL } from '../../lib/config.ts';

export const GET: APIRoute = async () => {
  const items = await feedItems();
  const feed = {
    version: 'https://jsonfeed.org/version/1.1',
    title: 'Bronzebeard news',
    home_page_url: `${SITE_URL}/news/`,
    feed_url: `${SITE_URL}/news/feed.json`,
    language: 'en',
    items: items.map((i) => ({ id: i.id, url: i.url, title: i.title, summary: i.summary, content_html: i.html, date_published: new Date(i.date).toISOString(), tags: [i.category], authors: [{ name: i.author }] })),
  };
  return new Response(JSON.stringify(feed, null, 2), { headers: { 'Content-Type': 'application/feed+json; charset=utf-8' } });
};
