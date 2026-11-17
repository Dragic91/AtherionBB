// atherion:// links the site hands to the launcher: only values the launcher accepts (deeplink.rs) produce a link.
import { describe, expect, it } from 'vitest';
import { armoryLink, newsLink, PLAY_LINK, shopLink } from '../../src/lib/launcher-link.ts';

describe('launcher deep links', () => {
  it('builds the launcher links', () => {
    expect(armoryLink('Thorgrim')).toBe('atherion://armory/Thorgrim');
    expect(shopLink('mount-big-battle-bear')).toBe('atherion://shop/mount-big-battle-bear');
    expect(newsLink('patch-1-2')).toBe('atherion://news/patch-1-2');
    expect(PLAY_LINK).toBe('atherion://play');
  });
  it('gives no link for values the launcher would ignore', () => {
    for (const n of ['', 'T', 'Thorgrimthorgr', 'Thor1', 'Thör', 'Thor grim', 'a/b']) expect(armoryLink(n)).toBeNull();
    for (const s of ['', 'Mount', 'a_b', 'a.b', 'a/b', 'x'.repeat(65)]) {
      expect(shopLink(s)).toBeNull();
      expect(newsLink(s)).toBeNull();
    }
  });
});
