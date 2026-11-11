import type { APIRoute } from 'astro';
import { BUILD_MODE, PUBLIC_MODE, SITE_URL } from '../lib/config.ts';
import { NOINDEX_PREFIXES } from '../lib/routes.ts';

// robots.txt (§6.1). Non-production builds disallow everything (staging must never be indexed).
export const GET: APIRoute = () => {
  const body = BUILD_MODE === 'production'
    ? ['User-agent: *', 'Allow: /account/login/', ...(PUBLIC_MODE ? ['Allow: /account/register/'] : []), ...NOINDEX_PREFIXES.map((p) => `Disallow: ${p}`), '', `Sitemap: ${SITE_URL}/sitemap-index.xml`, ''].join('\n')
    : ['User-agent: *', 'Disallow: /', ''].join('\n');
  return new Response(body, { headers: { 'Content-Type': 'text/plain; charset=utf-8' } });
};
