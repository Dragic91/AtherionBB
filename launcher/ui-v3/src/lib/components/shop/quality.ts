// Item quality (0-7) -> the global q-* name colour classes in app.css (6 = Ascension "Vanity" / artifact gold, 7 = heirloom).
const Q = ["poor", "common", "uncommon", "rare", "epic", "legendary", "artifact", "heirloom"] as const;
export const qClass = (q: number | null | undefined) => `q-${Q[q ?? 1] ?? "common"}`;
export const KIND_LABEL: Record<string, string> = { vanity: "Collection", item: "Item", service: "Service", bundle: "Bundle", points: "Points" };
