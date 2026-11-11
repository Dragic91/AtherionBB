import type { APIRoute } from 'astro';
import { SITE, SITE_URL } from '../../lib/config.ts';

// RFC 9116 security.txt. Expires is regenerated on every build (180 days ahead).
export const GET: APIRoute = () => {
  const expires = new Date(Date.now() + 180 * 864e5).toISOString().replace(/\.\d{3}Z$/, ".000Z");
  const body = [`Contact: ${SITE.securityContact}`, `Expires: ${expires}`, 'Preferred-Languages: en', `Canonical: ${SITE_URL}/.well-known/security.txt`, `Policy: ${SITE_URL}/bugs/#security-issues`, ''].join('\n');
  return new Response(body, { headers: { 'Content-Type': 'text/plain; charset=utf-8' } });
};
