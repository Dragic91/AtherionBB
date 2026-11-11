// Shared preview data (same file the three static mocks use). Engine wiring arrives in P16.4.
import "../../mocks/fake-data.js";
import "../../mocks/runes.js";

export interface NewsItem {
  id: string;
  date: string;
  category: "release" | "maintenance" | "news";
  title: string;
  body: string;
}
export interface Addon {
  id: string;
  title: string;
  category: string;
  description: string;
  enabled: boolean;
  core?: boolean;
}
export interface FakeData {
  launcher: { version: string };
  release: { version: string; channel: string; verifiedAgo: string; sizeUpdate: string };
  profiles: { id: "pristine" | "hd"; label: string }[];
  account: { name: string; characters: number };
  realm: { name: string; online: boolean; playersOnline: number; uptime: string; build: number; endpoint: string };
  news: NewsItem[];
  whatsNew: string[];
  addons: Addon[];
  yourAddons: { folder: string; title: string; version: string }[];
  progress: { phases: { id: string; label: string; share: number }[]; totalBytes: number; files: number };
}

const g = globalThis as unknown as { BB_FAKE: FakeData; BB_RUNES: string[] };
export const fake: FakeData = g.BB_FAKE;
export const runes: string[] = g.BB_RUNES;
