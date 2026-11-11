// Sanitising Markdown subset → data (LAUNCHER.md §2.5). No raw HTML ever reaches the DOM:
// components render these tokens with Svelte text nodes. Links: https only, opened externally.
export type Inline = { t: "text" | "strong" | "em"; v: string } | { t: "link"; v: string; href: string };
export type Block =
  | { t: "h1" | "h2" | "h3" | "p"; c: Inline[] }
  | { t: "ul"; items: Inline[][] };

export function inline(src: string): Inline[] {
  const out: Inline[] = [];
  const re = /\*\*([^*]+)\*\*|\*([^*]+)\*|\[([^\]]+)\]\((https:\/\/[^)\s]+)\)/g;
  let last = 0;
  let m: RegExpExecArray | null;
  while ((m = re.exec(src))) {
    if (m.index > last) out.push({ t: "text", v: src.slice(last, m.index) });
    if (m[1]) out.push({ t: "strong", v: m[1] });
    else if (m[2]) out.push({ t: "em", v: m[2] });
    else out.push({ t: "link", v: m[3], href: m[4] });
    last = re.lastIndex;
  }
  if (last < src.length) out.push({ t: "text", v: src.slice(last) });
  return out;
}

export function parse(md: string): Block[] {
  const blocks: Block[] = [];
  let list: Inline[][] | null = null;
  let para: string[] = [];
  const flushPara = () => {
    if (para.length) blocks.push({ t: "p", c: inline(para.join(" ")) });
    para = [];
  };
  const flushList = () => {
    if (list) blocks.push({ t: "ul", items: list });
    list = null;
  };
  for (const raw of md.replace(/\r/g, "").split("\n")) {
    const line = raw.trim();
    const h = /^(#{1,3})\s+(.*)$/.exec(line);
    const li = /^[-*]\s+(.*)$/.exec(line);
    if (!line) { flushPara(); flushList(); continue; }
    if (h) { flushPara(); flushList(); blocks.push({ t: (`h${h[1].length}` as "h1" | "h2" | "h3"), c: inline(h[2]) }); continue; }
    if (li) { flushPara(); (list ??= []).push(inline(li[1])); continue; }
    flushList();
    para.push(line);
  }
  flushPara();
  flushList();
  return blocks;
}
