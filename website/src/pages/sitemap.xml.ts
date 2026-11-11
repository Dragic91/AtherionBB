import type { APIRoute } from 'astro';
import { indexableRoutes } from '../lib/routes.ts';
import { BUILD_DATE, SITE_URL } from '../lib/config.ts';

// sitemap.xml: indexable routes only (§6.1). Published features only — the proof gate decides.
export const GET: APIRoute = async () => {
  const urls = (await indexableRoutes()).map((p) => `  <url><loc>${SITE_URL}${p}</loc><lastmod>${BUILD_DATE}</lastmod></url>`).join("\n");
  const xml = `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls}\n</urlset>\n`;
  return new Response(xml, { headers: { 'Content-Type': 'application/xml; charset=utf-8' } });
};
