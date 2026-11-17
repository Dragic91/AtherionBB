<script lang="ts" module>
  // Thin line icons from Lucide (ISC licence, bundled at build time via the `lucide` package; see ASSETS.md).
  import { ArchiveRestore,Rotate3d,Maximize2,Minimize2,ArrowLeft,ArrowLeftRight,ArrowRight,ArrowUpDown,Bell,BookOpen,Bug,ChartColumn,Check,ChevronDown,ChevronLeft,ChevronRight,ChevronUp,CircleX,Clock,Cloud,Copy,Cpu,Download,Ellipsis,ExternalLink,Eye,Folder,Funnel,Gem,Globe,Hammer,HardDrive,RotateCcwClock,House,Image,Inbox,Info,LayoutGrid,List,Lock,LogOut,Menu,MessageSquare,MessagesSquare,Minus,Mountain,Network,Newspaper,PanelRightClose,PanelRightOpen,Pause,Play,Plus,Power,Puzzle,RefreshCw,ScrollText,Search,Send,Settings,Shield,ShieldCheck,Sparkles,Square,SquareArrowOutUpRight,Star,Swords,Tag,Trash,TriangleAlert,User,UserCog,UserPlus,Users,Wrench,X,Heart,ShoppingCart,ShoppingBag,Gift,Coins,Wallet,Receipt,Store,Undo2,Gamepad2,Timer,Package,BadgePercent,CircleCheck,SlidersHorizontal } from "lucide";
  // The UI refers to icons by these short names only, so the set can be swapped in one place.

  type Node = [string, Record<string, string | number | undefined>][];
  /** Generic community/chat glyph used for the Discord card (no third-party brand marks). */
  const community: Node = [["path", { d: "M8 9h8M8 13h5" }], ["path", { d: "M5 4h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-6l-5 4v-4H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z" }]];

  export const ICONS = {
    home: House, news: Newspaper, scroll: ScrollText, helm: Swords, book: BookOpen, image: Image, chart: ChartColumn,
    user: User, users: Users, userPlus: UserPlus, userCog: UserCog, puzzle: Puzzle, gear: Settings, wrench: Wrench,
    bell: Bell, download: Download, refresh: RefreshCw, globe: Globe, chevDown: ChevronDown, chevUp: ChevronUp,
    chevLeft: ChevronLeft, chevRight: ChevronRight, arrowLeft: ArrowLeft, arrowRight: ArrowRight, close: X,
    minimize: Minus, maximize: Square, play: Play, pause: Pause, folder: Folder, search: Search, plus: Plus,
    check: Check, alert: TriangleAlert, info: Info, xCircle: CircleX, external: ExternalLink, popout: SquareArrowOutUpRight,
    star: Star, chat: MessageSquare, chats: MessagesSquare, shield: ShieldCheck, shieldPlain: Shield, hammer: Hammer,
    copy: Copy, trash: Trash, restore: ArchiveRestore, grid: LayoutGrid, list: List, sort: ArrowUpDown, logout: LogOut,
    swap: ArrowLeftRight, lock: Lock, cpu: Cpu, tray: Inbox, power: Power, clock: Clock, spark: Sparkles,
    mountain: Mountain, tag: Tag, send: Send, history: RotateCcwClock, eye: Eye, filter: Funnel, disk: HardDrive,
    network: Network, cloud: Cloud, rune: Gem, discord: community, menu: Menu, dots: Ellipsis,
    panelClose: PanelRightClose, panelOpen: PanelRightOpen,
    heart: Heart, cart: ShoppingCart, bag: ShoppingBag, gift: Gift, coins: Coins, wallet: Wallet, receipt: Receipt,
    store: Store, undo: Undo2, gamepad: Gamepad2, timer: Timer, package: Package, percent: BadgePercent,
    checkCircle: CircleCheck, sliders: SlidersHorizontal, bug: Bug,
    turntable: Rotate3d, expand: Maximize2, shrink: Minimize2,
  } as const satisfies Record<string, Node>;
  export type IconName = keyof typeof ICONS;
</script>

<script lang="ts">
  let { name, size = 18, stroke = 1.75, class: cls = "" }: { name: IconName; size?: number; stroke?: number; class?: string } = $props();
  const node = $derived(ICONS[name] as Node);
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
  focusable="false">{#each node as [tag, attrs]}<svelte:element this={tag} {...attrs} />{/each}</svg>
