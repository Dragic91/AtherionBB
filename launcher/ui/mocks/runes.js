/* Original rune glyphs for the "Runeforged Stone" direction (P16.2).
 * Each glyph is generated from a fixed seed as 2–4 straight strokes between points of a 3×4
 * grid — invented shapes, not copied from any game or alphabet. Plain script (no modules)
 * so the mocks open from file://; the app imports it for its side effect. */
(function (g) {
  var COLS = [0, 5, 10];
  var ROWS = [0, 6, 12, 18];
  function rng(seed) {
    var x = (seed * 2654435761) >>> 0 || 1;
    return function () {
      x ^= x << 13; x >>>= 0;
      x ^= x >>> 17;
      x ^= x << 5; x >>>= 0;
      return x / 4294967296;
    };
  }
  function glyph(i) {
    var r = rng(i + 7);
    var strokes = 2 + Math.floor(r() * 3);
    var d = "M5 0 L5 18 "; // every rune has a stave
    for (var s = 0; s < strokes; s++) {
      var a = [COLS[Math.floor(r() * 3)], ROWS[Math.floor(r() * 4)]];
      var b = [COLS[Math.floor(r() * 3)], ROWS[Math.floor(r() * 4)]];
      if (a[0] === b[0] && a[1] === b[1]) b = [10 - a[0], a[1] === 18 ? 12 : a[1] + 6];
      d += "M" + a[0] + " " + a[1] + " L" + b[0] + " " + b[1] + " ";
    }
    return d.trim();
  }
  var list = [];
  for (var i = 0; i < 24; i++) list.push(glyph(i));
  g.BB_RUNES = list; // 24 path strings in a 10×18 box
})(typeof globalThis !== "undefined" ? globalThis : window);
