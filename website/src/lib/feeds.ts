// Full-text HTML for RSS / JSON Feed: MDX components are flattened (news-export.ts), then rendered as Markdown.
import { createMarkdownProcessor } from '@astrojs/markdown-remark';
import { toCommonMark } from './news-export.ts';
import { newsPosts, newsUrl } from './content.ts';
import { SITE_URL } from './config.ts';

let processor: Awaited<ReturnType<typeof createMarkdownProcessor>> | null = null;

export async function feedItems() {
  processor ??= await createMarkdownProcessor({ syntaxHighlight: false });
  const posts = (await newsPosts()).slice(0, 20);
  return Promise.all(
    posts.map(async (p) => ({
      id: `${SITE_URL}${newsUrl(p)}`,
      url: `${SITE_URL}${newsUrl(p)}`,
      title: p.data.title,
      summary: p.data.summary,
      date: p.data.date,
      category: p.data.category,
      author: p.data.author,
      html: (await processor!.render(toCommonMark(p.body ?? '', SITE_URL))).code,
    })),
  );
}
