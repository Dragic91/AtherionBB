// The only components MDX content may use (WEBSITE §4.1; enforced by scripts/lint-content.ts).
import Callout from './Callout.astro';
import Figure from './Figure.astro';
import FeatureLink from './FeatureLink.astro';
import NewsLink from './NewsLink.astro';
import Stat from './Stat.astro';
import Spoiler from './Spoiler.astro';

export const mdxComponents = { Callout, Figure, FeatureLink, NewsLink, Stat, Spoiler };
