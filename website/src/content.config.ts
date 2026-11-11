// Content collections (WEBSITE §4.1/§4.2). Strict schemas: an unknown key or a bad value fails the build.
import { defineCollection } from 'astro:content';
import { glob } from 'astro/loaders';
import { z } from 'astro/zod';
import { CATEGORIES } from './lib/feature-map.ts';

const isoDate = z.string().regex(/^\d{4}-\d{2}-\d{2}$/, 'YYYY-MM-DD');
const slug = z.string().regex(/^[a-z0-9]+(?:-[a-z0-9]+)*$/, 'kebab-case slug');

export const featureSchema = z.strictObject({
  title: z.string().min(1).max(60),
  slug,
  category: z.enum(CATEGORIES),
  summary: z.string().min(1).max(160),
  inventory: z.array(z.string().regex(/^[A-Z]\d{2}$/)).min(1),
  numbers: z.array(z.strictObject({ label: z.string().min(1), value: z.string().min(1), source: z.string().min(1) })).default([]),
  screenshots: z.array(z.strictObject({ src: z.string(), alt: z.string().min(1), caption: z.string().optional() })).default([]),
  art: z.string().optional(),
  related: z.array(slug).default([]),
  sources: z.array(z.string().min(1)).min(1),
  order: z.number().int().default(100),
  draft: z.boolean().default(false),
  updated: isoDate,
});

export const NEWS_CATEGORIES = ['release', 'maintenance', 'event', 'dev-diary', 'news'] as const;
export const newsSchema = z
  .strictObject({
    title: z.string().min(1).max(90),
    slug,
    date: z.string().regex(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?(Z|[+-]\d{2}:\d{2})$/, 'ISO date-time with time zone'),
    author: z.string().min(1),
    category: z.enum(NEWS_CATEGORIES),
    summary: z.string().min(1).max(200),
    cover: z.string().optional(),
    tags: z.array(z.string()).default([]),
    features: z.array(slug).default([]),
    launcher: z.boolean().default(true),
    window: z.strictObject({ start: z.string(), end: z.string() }).optional(),
    draft: z.boolean().default(false),
  })
  .refine((d) => d.category !== 'maintenance' || d.window !== undefined, { message: 'maintenance posts need window {start,end}' });

export const timelineSchema = z
  .strictObject({
    title: z.string().min(1).max(100),
    date: isoDate.or(z.string().regex(/^\d{4}-\d{2}$/)).or(z.string().regex(/^\d{4}$/)).optional(),
    sortDate: isoDate.optional(),
    dateLabel: z.string().max(40).optional(),
    precision: z.enum(['day', 'month', 'approx']),
    era: z.enum(['live', 'restoration', 'next']),
    kind: z.enum(['content', 'systems', 'community', 'milestone']),
    body: z.string().min(1).max(280),
    confidence: z.enum(['high', 'med', 'low']),
    unverified: z.boolean().default(false),
    sources: z.array(z.string().min(1)).default([]),
    links: z.array(z.string()).default([]),
    plan: z.string().regex(/^P\d+(\.[A-Z0-9-]+)*$/).optional(),
    draft: z.boolean().default(false),
  })
  .refine((d) => d.era === 'next' || d.date !== undefined, { message: 'only "next" items may omit the date' })
  .refine((d) => d.era !== 'live' || d.sources.length > 0, { message: 'live-era items need sources[]' })
  .refine((d) => d.era !== 'restoration' || d.plan !== undefined, { message: 'restoration items need plan (a ticked PLAN.md box)' });

export const pageSchema = z.strictObject({
  title: z.string().min(1),
  description: z.string().min(1).max(200),
  version: z.string().optional(),
  effective: isoDate.optional(),
  updated: isoDate,
});

export const collections = {
  features: defineCollection({ loader: glob({ pattern: '**/*.mdx', base: './content/features' }), schema: featureSchema }),
  news: defineCollection({ loader: glob({ pattern: '**/*.mdx', base: './content/news' }), schema: newsSchema }),
  timeline: defineCollection({ loader: glob({ pattern: '**/*.md', base: './content/timeline' }), schema: timelineSchema }),
  pages: defineCollection({ loader: glob({ pattern: '*.md', base: './content/pages' }), schema: pageSchema }),
};
