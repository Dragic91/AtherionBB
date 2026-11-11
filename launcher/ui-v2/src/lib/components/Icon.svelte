<script lang="ts" module>
  // Original 24×24 stroke icon set drawn for this launcher (no third-party icon font).
  export const ICONS = {
    home: "M3 11 12 4l9 7M5 10v10h5v-6h4v6h5V10",
    news: "M4 5h13v14H6a2 2 0 0 1-2-2V5Zm13 4h3v8a2 2 0 0 1-2 2M8 9h5M8 13h5M8 16h3",
    scroll: "M7 4h11a2 2 0 0 1 2 2v1h-4M7 4a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8M7 4a2 2 0 0 1 2 2v12M12 9h4M12 13h4",
    helm: "M5 14a7 7 0 0 1 14 0v3H5v-3Zm7-7V4M9 17v3M15 17v3M8 12h8",
    book: "M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5v-15ZM4 20.5A2.5 2.5 0 0 0 6.5 23H20M9 8h7M9 12h5",
    image: "M4 5h16v14H4zM4 16l5-5 4 4 3-3 4 4M15 9.5h.01",
    chart: "M4 20V4M4 20h16M8 16v-5M12 16V8M16 16v-3",
    user: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm-7 8a7 7 0 0 1 14 0",
    users: "M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7Zm-6 9a6 6 0 0 1 12 0M16 4.5a3.5 3.5 0 0 1 0 6.5M18 14.5a6 6 0 0 1 3 5.5",
    puzzle: "M10 4h4v2a1.5 1.5 0 0 0 3 0V4h3v6h-2a1.5 1.5 0 0 0 0 3h2v7h-6v-2a1.5 1.5 0 0 0-3 0v2H4v-6h2a1.5 1.5 0 0 0 0-3H4V4h6Z",
    gear: "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6Zm7.4-3a7.4 7.4 0 0 0-.1-1.3l2-1.6-2-3.4-2.4 1a7.5 7.5 0 0 0-2.2-1.3L14.4 3h-4l-.4 2.4a7.5 7.5 0 0 0-2.2 1.3l-2.4-1-2 3.4 2 1.6a7.4 7.4 0 0 0 0 2.6l-2 1.6 2 3.4 2.4-1a7.5 7.5 0 0 0 2.2 1.3l.4 2.4h4l.4-2.4a7.5 7.5 0 0 0 2.2-1.3l2.4 1 2-3.4-2-1.6c.1-.4.1-.9.1-1.3Z",
    wrench: "M14.5 6.5a4 4 0 0 0 5 5L12 19a2.1 2.1 0 0 1-3-3l7.5-7.5Zm0 0L17 4l3 3-2.5 2.5M5 5l3 3",
    bell: "M6 16V11a6 6 0 1 1 12 0v5l1.5 2h-15L6 16Zm4 4a2 2 0 0 0 4 0",
    download: "M12 4v11m0 0-4-4m4 4 4-4M5 19h14",
    refresh: "M20 12a8 8 0 1 1-2.3-5.6M20 4v5h-5",
    globe: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Zm-9-9h18M12 3c2.5 2.6 3.8 5.6 3.8 9s-1.3 6.4-3.8 9c-2.5-2.6-3.8-5.6-3.8-9S9.5 5.6 12 3Z",
    chevDown: "m6 9 6 6 6-6",
    chevUp: "m6 15 6-6 6 6",
    chevLeft: "m15 6-6 6 6 6",
    chevRight: "m9 6 6 6-6 6",
    close: "M6 6l12 12M18 6 6 18",
    minimize: "M6 12h12",
    maximize: "M6 6h12v12H6z",
    play: "M8 5v14l11-7L8 5Z",
    pause: "M8 5v14M16 5v14",
    folder: "M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Z",
    search: "M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14Zm5-2 4 4",
    plus: "M12 5v14M5 12h14",
    check: "m5 12 5 5L20 7",
    alert: "M12 4 2.5 20h19L12 4Zm0 6v4m0 3h.01",
    info: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Zm0-10v6m0-9h.01",
    xCircle: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Zm-3-12 6 6m0-6-6 6",
    external: "M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5",
    star: "m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9L12 3Z",
    chat: "M4 5h16v11H9l-5 4V5Z",
    shield: "M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6l-8-3Z",
    hammer: "M14 4 9 9l2 2 5-5-2-2Zm-3 7-7 7 2 2 7-7M15 5l4 4-2 2-4-4",
    copy: "M9 9h11v11H9zM5 15V4h11",
    trash: "M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3",
    restore: "M4 12a8 8 0 1 0 2.3-5.6M4 4v5h5M12 8v4l3 2",
    grid: "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z",
    list: "M9 6h11M9 12h11M9 18h11M4 6h.01M4 12h.01M4 18h.01",
    sort: "M7 4v16m0 0-3-3m3 3 3-3M17 20V4m0 0-3 3m3-3 3 3",
    logout: "M15 4h4v16h-4M10 8l-4 4 4 4M6 12h10",
    swap: "M7 7h13m0 0-3-3m3 3-3 3M17 17H4m0 0 3-3m-3 3 3 3",
    lock: "M6 11h12v10H6zM8 11V8a4 4 0 0 1 8 0v3",
    cpu: "M7 7h10v10H7zM10 3v4M14 3v4M10 17v4M14 17v4M3 10h4M3 14h4M17 10h4M17 14h4",
    tray: "M4 14h4l2 3h4l2-3h4M4 14l2-9h12l2 9v6H4v-6Z",
    power: "M12 3v8M6.3 6.3a8 8 0 1 0 11.4 0",
    clock: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Zm0-13v5l3 2",
    spark: "M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M6 18l2.5-2.5M15.5 8.5 18 6",
    mountain: "M3 19 9 8l4 6 3-4 5 9H3Z",
    tag: "M3 12V4h8l10 10-8 8L3 12Zm5-4h.01",
    send: "M4 12 20 4l-4 16-4-7-8-1Z",
    history: "M4 12a8 8 0 1 0 2.3-5.6M4 4v5h5M12 8v4l3 2",
    eye: "M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Zm10 3a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z",
    filter: "M4 5h16l-6 8v6l-4-2v-4L4 5Z",
    disk: "M4 6a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6Zm0 9h16M8 18h.01",
    network: "M12 4v6M5 20v-4h14v4M12 10v6M9 4h6",
    cloud: "M7 18a5 5 0 0 1-.6-10A6 6 0 0 1 18 9a4.5 4.5 0 0 1-.5 9H7Z",
    rune: "M7 3v18M7 8l10-5M7 13l10 5",
    discord: "M8 8.5c2.6-1 5.4-1 8 0M7 16c3.2 1.4 6.8 1.4 10 0M6.5 7.5 5 15c1 1.6 2.4 2.6 4 3l1-2M17.5 7.5 19 15c-1 1.6-2.4 2.6-4 3l-1-2M9.5 12.5h.01M14.5 12.5h.01",
    menu: "M4 7h16M4 12h16M4 17h16",
    dots: "M5 12h.01M12 12h.01M19 12h.01",
  } as const;
  export type IconName = keyof typeof ICONS;
</script>

<script lang="ts">
  let { name, size = 18, stroke = 1.7, class: cls = "" }: { name: IconName; size?: number; stroke?: number; class?: string } = $props();
</script>

<svg
  class={cls}
  width={size}
  height={size}
  viewBox="0 0 24 24"
  fill="none"
  stroke="currentColor"
  stroke-width={stroke}
  stroke-linecap="round"
  stroke-linejoin="round"
  aria-hidden="true"
  focusable="false"><path d={ICONS[name]} /></svg>
