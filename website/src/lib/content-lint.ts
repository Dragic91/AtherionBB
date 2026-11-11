// MDX/Markdown body lint (WEBSITE §4.1): only the allowed components, no raw HTML.
export const ALLOWED_COMPONENTS = ['Callout', 'Figure', 'FeatureLink', 'NewsLink', 'Stat', 'Spoiler'];

/** Remove fenced and inline code so examples inside code are not linted. */
export function stripCode(md: string): string {
  return md.replace(/```[\s\S]*?```/g, '').replace(/~~~[\s\S]*?~~~/g, '').replace(/`[^`\n]*`/g, '');
}

export function lintMdx(body: string): string[] {
  const errors: string[] = [];
  const text = stripCode(body);
  if (/<\s*script\b/i.test(text)) errors.push('raw <script> is not allowed');
  if (/<\s*iframe\b/i.test(text)) errors.push('raw <iframe> is not allowed');
  if (/<\s*style\b/i.test(text)) errors.push('raw <style> is not allowed');
  if (/<[^>]*\son[a-z]+\s*=/i.test(text)) errors.push('on*= event handlers are not allowed');
  if (/^\s*(import|export)\s/m.test(text)) errors.push('MDX import/export statements are not allowed');
  if (/\{[^}]*\}/.test(text.replace(/\{#[\w-]+\}/g, ''))) errors.push('MDX expressions {…} are not allowed');
  for (const m of text.matchAll(/<\/?([A-Za-z][\w.]*)/g)) {
    const tag = m[1];
    if (!ALLOWED_COMPONENTS.includes(tag)) errors.push(`<${tag}> is not an allowed component (allowed: ${ALLOWED_COMPONENTS.join(', ')})`);
  }
  return [...new Set(errors)];
}
