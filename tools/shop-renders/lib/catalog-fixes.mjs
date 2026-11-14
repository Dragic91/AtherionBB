// Catalog corrections applied after the generated catalog (rev_20261120_02_bb_p20_catalog.sql), mirroring the core
// migration rev_20261125_01_bb_p20_bundle_names.sql (branch bb/p20-names): five bundle names that kept the description's
// "Webstore as part of the", and the Archmage's Reliquary Bundle that the catalog split in two by its article (one
// offer with all four contents, the duplicate hidden). Used by build / qa-v3 / sheets / report on resolve.json offers.
export const BUNDLE_NAMES = {
  'b-webstore-as-part-of-the-bundle': "Bundle of Ren'dorei",
  'b-webstore-as-part-of-the-gleaming-hoard-of-un': 'Gleaming Hoard of Unrelenting Justice Bundle',
  'b-webstore-as-part-of-the-golden-gryphon-rider': "Golden Gryphon Rider's Bundle",
  'b-webstore-as-part-of-the-moonlit-hoard-of-unr': 'Moonlit Hoard of Unrelenting Justice Bundle',
  'b-webstore-as-part-of-the-pearlescent-monarch-': "Pearlescent Monarch's Treasure Trove Bundle",
};
const MERGED = { from: 'b-the-archmage-s-reliquary-bundle', into: 'b-archmage-s-reliquary-bundle' };

export function applyCatalogFixes(offers) {
  const by = Object.fromEntries(offers.map((x) => [x.sku, x]));
  for (const [sku, name] of Object.entries(BUNDLE_NAMES)) if (by[sku]) by[sku].name = name;
  const a = by[MERGED.into], b = by[MERGED.from];
  if (a && b) {
    a.lines = [...new Set([...(a.lines || []), ...(b.lines || [])])].sort();
    b.hidden = true; // still rendered (its SKU may sit in an order), not sold
  }
  return offers;
}
