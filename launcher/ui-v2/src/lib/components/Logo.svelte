<script lang="ts">
  // Original Bronzebeard lockup: rune-ringed forge medallion (snow peaks over an anvil), an
  // engraved bronze nameplate with bevelled gold lettering, and a "Warcraft Reborn" ribbon.
  // Drawn for this project; set in Cinzel Decorative / Cinzel (SIL OFL). No game logo is imitated.
  let { width = 280, variant = "full", animate = true }: { width?: number; variant?: "full" | "mark"; animate?: boolean } = $props();
  const uid = `lg${Math.random().toString(36).slice(2, 8)}`;
  const id = (s: string) => `${uid}-${s}`;
  const url = (s: string) => `url(#${uid}-${s})`;
  // Elder-futhark-like strokes, our own simplified glyphs (not a font).
  const glyphs = [
    "M0-5V5M0-5 3-2M0 0 3 3", "M-2-5V5M-2-5 2 0-2 5", "M0-5V5M-3-3 3 3", "M-2-5V5M2-5V5M-2-1 2 1",
    "M0-5V5M0-5 3-3M0-1 3-3", "M-3-5 3 5M3-5-3 5", "M0-5V5M-3-1H3", "M-2-5 2 0-2 5",
  ];
  const ring = Array.from({ length: 24 }, (_, i) => ({ a: i * 15, g: glyphs[(i * 5) % glyphs.length] }));
</script>

{#if variant === "mark"}
  <svg class="logo mark" width={width} height={width} viewBox="210 8 140 140" role="img" aria-label="Bronzebeard">
    {@render defs()}
    {@render medallion()}
  </svg>
{:else}
  <svg class="logo" class:anim={animate} width={width} height={width * (232 / 560)} viewBox="0 0 560 232" role="img" aria-label="Bronzebeard — Warcraft Reborn">
    {@render defs()}
    <!-- ember bloom behind the lockup -->
    <ellipse cx="280" cy="140" rx="250" ry="78" fill={url("bloom")} />
    <!-- nameplate -->
    <g filter={url("drop")}>
      <path d="M22 152 58 118H502L538 152 502 186H58Z" fill={url("iron")} stroke={url("rim")} stroke-width="3.2" />
      <path d="M38 152 63 126H497L522 152 497 178H63Z" fill="none" stroke={url("rimThin")} stroke-width="1" opacity=".85" />
      <!-- engraved knotwork lines at the plate ends -->
      <path d="M44 152h22l8-8M44 152h22l8 8M516 152h-22l-8-8M516 152h-22l-8 8" stroke={url("rimThin")} stroke-width="1.4" fill="none" opacity=".9" />
      {#each [[70, 132], [70, 172], [490, 132], [490, 172]] as [x, y]}
        <circle cx={x} cy={y} r="3.1" fill={url("rivet")} stroke="#2a1606" stroke-width=".8" />
      {/each}
    </g>
    <!-- wordmark: shadow, beveled gold, sheen -->
    <text x="280" y="170" text-anchor="middle" textLength="408" lengthAdjust="spacingAndGlyphs" class="word shadow">BRONZEBEARD</text>
    <text x="280" y="167" text-anchor="middle" textLength="408" lengthAdjust="spacingAndGlyphs" class="word" fill={url("goldText")} filter={url("bevel")}>BRONZEBEARD</text>
    <clipPath id={id("wordClip")}>
      <text x="280" y="167" text-anchor="middle" textLength="408" lengthAdjust="spacingAndGlyphs" class="word">BRONZEBEARD</text>
    </clipPath>
    <g clip-path={url("wordClip")}>
      <rect class="sheen" x="-140" y="110" width="120" height="80" fill={url("sheen")} />
    </g>
    <!-- ribbon -->
    <g filter={url("drop")}>
      <path d="M150 192h-22l10 12-10 12h30Z" fill="#3b220d" stroke={url("rimThin")} stroke-width="1" />
      <path d="M410 192h22l-10 12 10 12h-30Z" fill="#3b220d" stroke={url("rimThin")} stroke-width="1" />
      <path d="M156 188H404L414 204 404 220H156L146 204Z" fill={url("ribbon")} stroke={url("rim")} stroke-width="1.6" />
    </g>
    <text x="280" y="209.5" text-anchor="middle" class="sub" fill={url("goldFlat")} textLength="196" lengthAdjust="spacing">WARCRAFT REBORN</text>
    {@render medallion()}
  </svg>
{/if}

{#snippet medallion()}
  <g transform="translate(280 74)">
    <g filter={url("drop")}>
      <circle r="64" fill={url("rimDeep")} />
      <circle r="60" fill={url("iron")} stroke={url("rim")} stroke-width="5" />
      <circle r="44" fill={url("disc")} stroke={url("rimThin")} stroke-width="1.4" />
    </g>
    <!-- rune ring -->
    <g class="runes" stroke={url("goldFlat")} stroke-width="1.15" fill="none" stroke-linecap="round">
      {#each ring as r}
        <path d={r.g} transform={`rotate(${r.a}) translate(0 -52)`} />
      {/each}
    </g>
    <!-- snow peaks -->
    <clipPath id={id("discClip")}><circle r="43" /></clipPath>
    <g clip-path={url("discClip")}>
      <path d="M-46 22-24-6-14 4 0-24 14 2 22-8 46 22Z" fill="#141a20" />
      <path d="M-24-6-17 2-20 5-14 4ZM0-24 8-11 3-8 7-4 0-9-6-3-4-9-9-10ZM22-8 27-2 22 0Z" fill={url("snow")} />
      <path d="M-46 30-30 14-18 22-6 10 8 20 20 12 46 30Z" fill="#0b0e11" opacity=".9" />
    </g>
    <!-- anvil -->
    <g filter={url("bevel")}>
      <path d="M-22 18H20c-2 4-7 6-12 6H4v6h8v6h-24v-6h8v-6h-4c-6 0-12-3-14-8 2 0 4 0 4 2Z" fill={url("goldText")} stroke="#2a1606" stroke-width=".9" />
    </g>
    <!-- forge spark -->
    <g class="spark">
      <circle cy="-4" r="9" fill={url("spark")} />
      <path d="M0-13V5M-9-4H9" stroke="#fff3cf" stroke-width="1.2" stroke-linecap="round" opacity=".9" />
    </g>
    <!-- crown gem -->
    <path d="M0-74 7-64 0-56-7-64Z" fill={url("gem")} stroke="#3b1d07" stroke-width="1" />
  </g>
{/snippet}

{#snippet defs()}
  <defs>
    <radialGradient id={id("bloom")}>
      <stop offset="0" stop-color="#ff9a45" stop-opacity=".38" />
      <stop offset=".55" stop-color="#ff7a2f" stop-opacity=".12" />
      <stop offset="1" stop-color="#ff7a2f" stop-opacity="0" />
    </radialGradient>
    <linearGradient id={id("goldText")} x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#fff8df" />
      <stop offset=".28" stop-color="#ffe09a" />
      <stop offset=".5" stop-color="#dc9d45" />
      <stop offset=".54" stop-color="#8d561a" />
      <stop offset=".72" stop-color="#c88b3b" />
      <stop offset="1" stop-color="#f8d78e" />
    </linearGradient>
    <linearGradient id={id("goldFlat")} x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#ffe7b0" />
      <stop offset="1" stop-color="#d79d4c" />
    </linearGradient>
    <linearGradient id={id("rim")} x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#fbe2a6" />
      <stop offset=".45" stop-color="#b47a35" />
      <stop offset=".55" stop-color="#6d4113" />
      <stop offset="1" stop-color="#d9a456" />
    </linearGradient>
    <linearGradient id={id("rimThin")} x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#e9bf74" />
      <stop offset="1" stop-color="#8a5a24" />
    </linearGradient>
    <radialGradient id={id("rimDeep")}>
      <stop offset=".85" stop-color="#000" stop-opacity=".0" />
      <stop offset="1" stop-color="#000" stop-opacity=".6" />
    </radialGradient>
    <linearGradient id={id("iron")} x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#2f2a25" />
      <stop offset=".5" stop-color="#16130f" />
      <stop offset="1" stop-color="#0b0907" />
    </linearGradient>
    <radialGradient id={id("disc")} cx=".5" cy=".35" r=".75">
      <stop offset="0" stop-color="#5a2a10" />
      <stop offset=".45" stop-color="#25140b" />
      <stop offset="1" stop-color="#0a0806" />
    </radialGradient>
    <linearGradient id={id("snow")} x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#ffffff" />
      <stop offset="1" stop-color="#ffd9a0" />
    </linearGradient>
    <linearGradient id={id("ribbon")} x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#5b2e10" />
      <stop offset=".5" stop-color="#3a1c08" />
      <stop offset="1" stop-color="#241104" />
    </linearGradient>
    <radialGradient id={id("rivet")} cx=".35" cy=".35">
      <stop offset="0" stop-color="#fff2c8" />
      <stop offset=".5" stop-color="#c58a3d" />
      <stop offset="1" stop-color="#5a3510" />
    </radialGradient>
    <radialGradient id={id("spark")}>
      <stop offset="0" stop-color="#fff6d8" />
      <stop offset=".35" stop-color="#ffb45a" stop-opacity=".9" />
      <stop offset="1" stop-color="#ff6a1f" stop-opacity="0" />
    </radialGradient>
    <linearGradient id={id("gem")} x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#ffd59a" />
      <stop offset=".5" stop-color="#ff7a2c" />
      <stop offset="1" stop-color="#8a2a08" />
    </linearGradient>
    <linearGradient id={id("sheen")} x1="0" y1="0" x2="1" y2="0">
      <stop offset="0" stop-color="#fff" stop-opacity="0" />
      <stop offset=".5" stop-color="#fffbe8" stop-opacity=".7" />
      <stop offset="1" stop-color="#fff" stop-opacity="0" />
    </linearGradient>
    <filter id={id("bevel")} x="-5%" y="-20%" width="110%" height="140%">
      <feGaussianBlur in="SourceAlpha" stdDeviation="1.1" result="b" />
      <feSpecularLighting in="b" surfaceScale="2.6" specularConstant="1" specularExponent="20" lighting-color="#fff1cc" result="s">
        <feDistantLight azimuth="235" elevation="50" />
      </feSpecularLighting>
      <feComposite in="s" in2="SourceAlpha" operator="in" result="s2" />
      <feComposite in="SourceGraphic" in2="s2" operator="arithmetic" k1="0" k2="1" k3=".75" k4="0" />
    </filter>
    <filter id={id("drop")} x="-10%" y="-20%" width="120%" height="150%">
      <feDropShadow dx="0" dy="3" stdDeviation="3" flood-color="#000" flood-opacity=".75" />
    </filter>
  </defs>
{/snippet}

<style>
  .logo { display: block; overflow: visible; }
  .word {
    font-family: var(--f-deco);
    font-weight: 900;
    font-size: 47px;
    letter-spacing: 0.02em;
  }
  .word.shadow { fill: #000; opacity: 0.7; }
  .sub {
    font-family: var(--f-display);
    font-weight: 700;
    font-size: 14px;
    letter-spacing: 0.32em;
  }
  .sheen { opacity: 0; }
  .anim .sheen { animation: sheen 7s var(--ease-in-out) 1.2s infinite; }
  @keyframes sheen {
    0% { transform: translateX(0); opacity: 0; }
    8% { opacity: 1; }
    30% { transform: translateX(720px); opacity: 1; }
    31%, 100% { transform: translateX(720px); opacity: 0; }
  }
  .anim .spark { animation: spark 3.2s ease-in-out infinite; transform-origin: 0 -4px; }
  @keyframes spark { 50% { opacity: 0.65; transform: scale(0.86); } }
</style>
