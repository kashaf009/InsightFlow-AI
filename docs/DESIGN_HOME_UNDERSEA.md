---
name: Deep Current
scope: Marketing home page (/) and authenticated app surfaces (/chat, /dashboards, /reports)
status: Implemented
colors:
  abyss: '#020a1a'
  deep: '#071733'
  ocean: '#0d2347'
  horizon: '#08204a'
  primary: '#38bdf8'
  glow: '#7dd3fc'
  ice: '#bae6fd'
  foam: '#eef7ff'
  mist: '#93aac8'
  actionDeep: '#1e40af'
  line: 'rgba(125, 211, 252, 0.14)'
  lineStrong: 'rgba(125, 211, 252, 0.26)'
  glass: 'rgba(7, 23, 51, 0.62)'
  soon: '#a5b4fc'
typography:
  display:
    fontFamily: Newsreader
    weight: '400'
    letterSpacing: -0.03em
  ui:
    fontFamily: Plus Jakarta Sans
    weights: '400 · 500 · 600 · 700'
  hero:
    fontFamily: Newsreader
    fontSize: clamp(3.1rem, 7.6vw, 6.6rem)
    lineHeight: '0.96'
  sectionTitle:
    fontFamily: Newsreader
    fontSize: clamp(2.1rem, 3.6vw, 3.3rem)
    lineHeight: '1.06'
  body:
    fontFamily: Plus Jakarta Sans
    fontSize: 15.5px
    lineHeight: '1.72'
  eyebrow:
    fontFamily: Plus Jakarta Sans
    fontSize: 10px
    weight: '700'
    letterSpacing: 0.24em
rounded:
  chip: 999px
  control: 999px
  panel: 20px
  card: 26px
  dashboard: 28px
  feature: 36px
spacing:
  envelope: min(calc(100% - 48px), 1280px)
  sectionY: 104px
  gutter: 24px
  cardPadding: 34px
motion:
  ease: power3.out
  introDuration: 0.9s
  revealDuration: 1.0s
  tiltMax: 7deg / 9deg
  depthRange: 120m – 3880m
---

# Deep Current — InsightFlow AI Home Theme

> **Scope.** This document describes the Deep Current system used by the home
> page (`/`), the authentication screens (`/login`, `/signup`,
> `/forgot-password`, `/auth/callback`), and the authenticated workspace. Each
> surface owns a separate class namespace — `.home-*`, `.auth-*`, and
> `.workspace-*` / `.ws-*` — but all three share the same navy/blue palette and
> glass materials. Do not leak one namespace's component classes into another.

## Brand & Style

**Undersea clarity, evidence first.** The home page is a descent, not a landing
page in the usual sense: the visitor drops from a lit surface into a dark navy
trench where data becomes visible. The mood is cinematic and quiet — deep navy
architecture, cold light-blue highlights, glass surfaces, and slow marine
motion. It should feel like instrumentation inside a submersible, not an
aquarium.

Three ideas drive every decision:

1. **Depth = trust.** The scroll is a dive. The depth rail counts metres as the
   page advances, and the WebGL scene pushes the camera down with it.
2. **Light = information.** Only data, status, and primary actions earn the
   light blue. Everything else recedes into navy.
3. **Motion = water.** Motion is continuous, low-amplitude, and physical:
   drifting particles, rotating solids, pointer parallax, and scroll-scrubbed
   currents. Never bouncy, never playful.

**Prohibitions.** No teal/cyan drift, no warm paper tones, no rainbow gradients,
no glassmorphism without a functional border, no scroll-jacking, no autoplaying
audio, and no motion that blocks reading or input.

## Colors

The palette is a two-family system: **abyssal navy** builds the world; **glacial
blue** marks what matters. The ratio should stay around 85% navy, 12% blue, 3%
white.

| Token | Value | Role |
| --- | --- | --- |
| `--abyss` | `#020a1a` | Deepest background, footer, page base |
| `--deep` | `#071733` | Mid-water background, ghost buttons |
| `--ocean` | `#0d2347` | Raised navy surfaces, card interiors |
| `--horizon` | `#08204a` | Upper-water gradient stop |
| `--aqua` | `#38bdf8` | Primary action, live status, KPI accents |
| `--glow` | `#7dd3fc` | Link/CTA text, icons, focus ring |
| `--kelp` | `#1e40af` | Deep action blue, pipeline progress origin |
| `--ice` | `#bae6fd` | Highlight text, chart stroke end, gradient tips |
| `--foam` | `#eef7ff` | Primary text and display headings |
| `--mist` | `#93aac8` | Secondary text, captions, metadata |
| `--line` | `rgba(125, 211, 252, 0.14)` | Hairline borders and dividers |
| `--line-strong` | `rgba(125, 211, 252, 0.26)` | Hover borders, panel perimeters |
| `--glass` | `rgba(7, 23, 51, 0.62)` | Translucent nav and overlays |
| `--coral` | `#a5b4fc` | “Coming soon” / muted status (indigo, not red) |

**Background recipe** (`.home-page`):

```css
background:
  radial-gradient(120% 70% at 50% -10%, #0d2a5e 0%, rgba(13, 42, 94, 0) 58%),
  linear-gradient(180deg, #030f24 0%, #071733 34%, #08204a 62%, #020a1a 100%);
```

**Light recipes.** Primary buttons use `linear-gradient(135deg, #38bdf8,
#7dd3fc)` with ink text `#03202a`. Hero accent words use the same blue family as
gradient text with a soft `drop-shadow(0 0 32px rgba(125, 211, 252, 0.28))`.
Aurora glows are always radial, low-opacity (0.06–0.24), and clipped to their
component — never page-wide washes.

**Contrast rules.** Body copy on navy is `--mist` (AA at 15px+). Headings and
figures are `--foam`. Never place `--mist` text on a light blue fill, and never
set primary blue text on `--abyss` below 14px — use `--glow` or `--ice`
instead.

## Typography

The contrast between a literary serif and a technical sans is the theme's
signature.

- **Display / headings — Newsreader 400.** Hero, section titles, agent names,
  KPI figures, CTA. Tight negative tracking (`-0.02em` to `-0.035em`). Never
  bold display type: weight comes from size and light.
- **UI / body — Plus Jakarta Sans.** Navigation, buttons, labels, tables,
  captions, chips. Weights 400/500/600/700.
- **Kickers — 10px uppercase, 0.24em tracking**, preceded by a 30px gradient
  rule in `--aqua`. They orient the dive: `01 — AGENTS`, `02 — METHOD`, etc.
- **Data — tabular numerals everywhere.** `font-variant-numeric: tabular-nums`
  on KPIs, stats, depth meter, axis labels, and table cells.
- **Hero scale** — `clamp(3.1rem, 7.6vw, 6.6rem)`, line-height `0.96`,
  max-width 980px, balanced wrapping. Accent words take the blue gradient.

## Layout & Spacing

- **Envelope:** `min(calc(100% - 48px), 1280px)` for all sections. The hero
  uses a narrower 1040px reading column.
- **Header:** 78px fixed glass bar; page content starts at `padding-top: 78px`.
- **Hero:** full-viewport (`min-height: 100vh`), centered, 96px top / 148px
  bottom padding, scroll cue pinned near the bottom.
- **Sections:** vertical rhythm of 104px (64px under 640px), separated by
  hairline rules only when needed. No alternating background blocks.
- **Grids:** agents `2 × 1fr`; capabilities `3 × 1fr`; method `3 × 1fr`;
  pipeline `4 × 1fr`; KPIs `3 × 1fr`. All collapse to one column at 640px.
- **Depth rail:** fixed at right 26px, vertically centered; 2px × 132px track.
  Hidden at ≤1120px so it never crowds the content or CTAs.
- **Breakpoints:** 1120px (rail hidden, nav tightens), 920px (header becomes
  two-column, hero stats compress), 640px (single column, reduced padding).

## Elevation, Materials & Depth

Depth is built from translucency and light, not from drop shadows alone.

- **Glass surfaces:** `background: rgba(…navy…, 0.55–0.94)` +
  `backdrop-filter: blur(12–20px)` + 1px `--line` border + an inset top
  highlight `inset 0 1px 0 rgba(186, 230, 253, 0.06–0.1)`.
- **Card shadows:** `0 26px 70px rgba(0, 8, 14, 0.38)` for agent cards,
  `0 40px 100px rgba(0, 8, 14, 0.45)` for the dashboard, scaled up on hover.
  Shadows are always cool and low-opacity; never black at >0.5.
- **Glow:** reserved for live state and interaction focus. Radial glow follows
  the pointer via `--glow-x` / `--glow-y` on `.home-agent-glow`.
- **Depth cues:** fixed WebGL scene → fixed atmosphere veil → scrolling content
  (z-index 2) → fixed depth rail (z-index 40) → fixed header (z-index 50).
  Content sections always sit above the scene and keep a readable veil.

## 3D Visual System

Four layers share the same navy/blue material language. All are decorative:
each has `aria-hidden="true"`, a CSS fallback, and no essential copy.

### 1. `UnderwaterScene` — the world

- Fixed full-viewport Three.js canvas behind all content, `pointer-events:
  none`.
- Custom caustic ShaderMaterial plane, volumetric light shafts, marine snow
  points, rising bubbles, drifting current lines, and bioluminescent orb
  sprites.
- Pointer parallax moves the camera ±0.9 / ±0.7; scroll progress dives it
  −3.4 in Y and −1.1 in Z.
- `FogExp2(0x03102a, 0.038)` for water falloff.
- DPR capped at **1.5**; rendering pauses on `document.hidden`; reduced motion
  renders one static frame; WebGL failure sets `[data-fallback="true"]` and
  reveals a layered navy CSS gradient.

### 2. `Chart3D` — the data

- A 290–400px interactive bar chart inside the sample dashboard:
  four extruded bars (`Jul $24.8k → Oct $38.1k`), wireframe edges, glow plates,
  a grid floor, floating value sprites, and ambient particles.
- Bars rise with an overshoot (`easeOutBack`), values fade in, labels are canvas
  sprites in Plus Jakarta Sans.
- Drag to rotate: horizontal drag spins Y, vertical drag tilts X (−0.1 to 0.24
  rad). After 1.6s idle it resumes a slow auto-spin.
- DPR capped at 1.75; `IntersectionObserver` starts/stops rendering at 30%
  visibility; `visibilitychange` pauses; reduced motion draws a static posed
  frame.
- Hidden via `[data-active="false"]` when the Line or Table view is selected,
  but kept mounted so returning to 3D does not rebuild the scene.
- Hint chip: `3D ROTATION · Drag to rotate`.

### 3. `AgentEmblem3D` — the agents

- 104×104px glass emblem at the top of each agent card.
- **Data Analysis:** a metallic torus knot with a wireframe overlay, two
  inclined orbit rings, orbiting light nodes, additive glow sprite. Continuous
  slow Y rotation + breathing.
- **Blog Generation:** two hinged page slabs with illuminated edges, a spine,
  and three rising glyph cubes that fade as they climb. Slower, calmer motion
  and slightly lower contrast to signal “coming soon”.
- Both respond to global pointer position with damped rotation (±0.55 / ±0.28
  for analysis, ±0.3 / ±0.18 for blog).
- DPR 1.75, visibility + intersection pauses, full geometry/material/texture
  disposal on unmount, `[data-fallback="true"]` radial glow fallback.

### 4. CSS 3D capability icons

- Each capability tile carries a layered 3D glyph: a blurred radial glow, a
  tilted back plate (`rotateX(54deg) rotateZ(-38deg)`), and a raised icon slab
  (`rotateX(18deg) rotateZ(-16deg) translateZ(12px)`).
- Parent sets `perspective: 640px`; hover lifts the slab to `translateZ(26px)`
  and flattens the rotation over 460ms with
  `cubic-bezier(0.22, 1, 0.36, 1)`.
- These are pure CSS — no extra WebGL contexts.

**Context budget.** Keep at most four simultaneous WebGL contexts on the home
page (scene + two emblems + chart). Do not add per-card canvases; use CSS 3D for
repeated elements.

## App Surfaces (Authenticated)

The workspace, chat, dashboard, and report screens extend Deep Current without
copying the marketing layout. They keep the same navy/blue material language at a
denser, quieter intensity so stored data stays the focal point. Home-page classes
(`.home-*`) are never reused here; app styling lives in a separate `.workspace-*`
/ `.ws-*` block at the end of `globals.css`.

### Type

App surfaces use **Geist** for UI, data labels, body copy, and headings, with
**Geist Mono** for tabular metadata and numeric cells. Geist is drawn for dense
product interfaces: it stays crisp at 11–13px on dark surfaces, has rigorous
numerals, and its slightly technical geometry matches the Deep Current precision
better than a humanist UI face or an editorial serif. Display headings are Geist
500 with −0.025em tracking. Material Symbols stay for icons. Marketing and auth
use Newsreader for display and Plus Jakarta Sans for UI, as they did before.

### Palette mapping

The former Calm Editorial values map one-to-one onto Deep Current so DOM
structure, copy, and behaviour are untouched:

| Editorial role | Old value | Deep Current value |
| --- | --- | --- |
| Page base | `#faf9f3` | `#020a1a` |
| Raised surface | `#ffffff` / `#f5f4ee` | `#071733` / `#0a1e3e` |
| Muted surface | `#efeee8` / `#e3e3dd` | `#10294f` / `#1b3d6b` |
| Strong line | `#c1c8c1` | `#2a5486` |
| Primary ink | `#1b1c19` | `#eef7ff` |
| Body ink | `#414943` | `#b6c9e2` |
| Secondary ink | `#4f6356` | `#93aac8` |
| Metadata ink | `#717973` | `#7f9ab9` |
| Action | `#47715b` / `#2f5844` | `#38bdf8` / `#7dd3fc` |
| Action label | `#ffffff` | `#03202a` |
| Error | `#932a22` / `#ffdad6` | `#fca5a5` / `#3a1620` |
| Warning | `#7a5c1e` / `#fdf8ea` | `#fcd34d` / `#2a2312` |

Primary buttons use `#38bdf8` with `#03202a` text (never white on blue). Ring
offsets inside `.workspace-shell` are forced to `#020a1a` so focus rings read as
a deliberate halo rather than a white box.

### 3D layers

- **`WorkspaceOcean`** — a fixed, `aria-hidden` Three.js backdrop behind the app.
  Two current-line layers, marine snow (160 mobile / 380 desktop), bioluminescent
  orb sprites, and a light `FogExp2(0x020a1a)`. DPR capped at 1.25; pauses when
  hidden; renders one static frame under reduced motion; CSS gradient fallback if
  WebGL is unavailable. Deliberately quieter than `UnderwaterScene`.
- **`WorkspaceEmblem3D`** — one bounded 46px emblem in each section header and a
  116px emblem in the chat empty state. Three variants share materials: `chat`
  (wireframe data core + orbit nodes), `dashboard` (three extruded columns on a
  glowing plate), `report` (stacked page slabs with rising glyph cubes). Each
  instance owns a canvas, starts/stops with `IntersectionObserver`, and disposes
  all geometry/material/texture.
- **`ws-brand-orb`** — a pure-CSS 3D water bead in the shell header with two
  counter-rotating orbit rings. No extra WebGL context.
- **`ws-orb`** — a CSS-only 3D bead used as the agent avatar beside assistant
  messages and as the live activity lamp. Cyan for the agent, glacial blue for
  the user; rings and glow animate only while the tab is visible.
- **`ws-artifact`** — a CSS 3D result card rendered inside chat when a message
  carries a `dashboard_id` or `report_id`. The whole card is a link, so one click
  dives from chat into the saved dashboard or report; its layered icon stage
  tilts in perspective and the arrow lifts on hover/focus.
- **`ws-btn3d`** — a shared button depth system (`--primary`, `--ghost`,
  `--danger`, `--icon`). Solid bottom edge, inset highlight, 2D hover lift,
  press compression, and a one-shot light sweep. The sweep is an extra
  background layer driven by `background-position`, so it always paints behind
  the label. The buttons deliberately stay flat: an earlier version rotated them
  in 3D on hover, and inside the `preserve-3d` composer half the button sank
  behind the composer's own background plane and disappeared. The composer is no
  longer `preserve-3d`. Applied to primary and secondary app actions; disabled
  states drop the lift and desaturate.
- **`ws-card`** — 2D tilt with a cursor-following radial glow written to
  `--ws-glow-x` / `--ws-glow-y`. Applied to KPI cards, list cards, and the chat
  empty state only; dense tables and report prose stay flat.

### Motion

`useWorkspaceMotion` lazy-imports GSAP so the server render and node tests never
load browser-only code. Inside a `gsap.context()` scoped to the shell it runs a
short header/rail/nav entrance, a route-arrival dive on `[data-ws-page]`
(perspective, small rise, blur clear), staggers `[data-ws-reveal]`, and binds
fine-pointer tilt to `[data-ws-tilt]`. Because each workspace route mounts its
own shell, that arrival animation also plays when moving from chat to a
dashboard or report. `ws-route-sweep` adds one CSS pressure ring per arrival.
A `MutationObserver` reveals streamed chat messages and newly rendered widgets.
The entrance class `ws-motion-pending` holds targets at opacity 0 until GSAP is
ready, so content never flashes and re-animates. Animation uses transform,
opacity, and a short filter fade, `clearProps` after each entrance, and every
listener/observer is torn down on unmount. Reduced motion skips GSAP entirely,
hides the sweep, and collapses transitions to 0.01ms.

### Charts on dark glass

Recharts grid lines use `#1b3d6b`, axes `#2a5486`, tick labels `#7f9ab9` /
`#b6c9e2`, the line `#7dd3fc`, and bars `#38bdf8`. Tooltips set an explicit
`#071733` background, `#2a5486` border, and `#eef7ff` text instead of inheriting
light-theme defaults.

### Auth surfaces

Login, signup, and password reset share `AuthPageShell` and the `.auth-*`
stylesheet in `frontend/src/features/auth/auth-ui.css`. They do not reuse
`.home-*` component classes, but they do use the same palette, glass recipe, and
Newsreader/Plus Jakarta pairing:

- **Backdrop:** fixed navy gradient with two low-opacity radial blue glows and a
  faint particle grid. The glow drifts slowly; reduced motion renders it still.
- **Header/footer:** 78px glass bar with a 32px water-glyph mark, plus a hairline
  abyss footer. Both stay on every auth state, including loading and errors.
- **Form pages only:** a two-column shell pairs a decorative brand panel
  (statement, three evidence points, depth meter) with the form. Status and
  callback pages omit it so short messages stay focused. At ≤980px the panel is
  hidden and the form centers.
- **Card:** 26px glass panel, 1px `--auth-line` border, inset top highlight, and
  34px padding. Primary action is the same blue pill as the home page with
  `#03202a` label and a blue glow; focus rings use `--auth-glow`.
- **Inputs:** navy fill, hairline border, ice text, mist placeholders, and a
  3px blue focus halo. Invalid fields use the mapped error red.
- **States:** confirmation, session-expired, and error banners keep their
  existing roles/live regions but use dark mapped surfaces and legible text.
  Password toggles and spinners stay vertically centered with their labels.

Auth behaviour, validation, redirects, and Supabase calls are unchanged; this
is a visual system only.

## Components

### Header / navigation
Fixed, 78px, glass navy gradient. Left wordmark: 34px rounded mark with a water
glyph, “InsightFlow AI” in Newsreader. Center nav: Platform, Agents, Method,
Capabilities — `--mist`, hover `--foam`. Right: Sign in (text), primary pill
CTA, and a circular profile button with a dropdown (identity, sign out, or
sign-in link). Auth-aware: `/chat` when signed in, `/signup?next=%2Fchat`
otherwise.

### Buttons
Pill-shaped, 15px × 26px padding, 14px/600. **Primary:** blue gradient, ink text,
blue glow shadow. **Ghost:** `--line-strong` border, translucent navy fill,
foam text. **Small:** 10px × 18px. All buttons are magnetic on fine pointers
(translate up to 14px × 10px toward the cursor) and show a 2px `--glow` focus
ring with 3px offset. Exactly one primary CTA per viewport region.

### Hero
Status eyebrow (“Conversational data intelligence”) → masked word-by-word
headline “Two agents. One source of truth.” → 640px supporting copy → primary
(“Open the workspace”) + ghost (“See a live sample”) → three KPI stats (14,290
Rows cleaned · 42 KPIs verified · 100% Evidence trail) → scroll cue with an
animated descending line. Accent words: “source of truth.”

### Agent cards
Two glass cards with pointer tilt and a radial glow that follows the cursor.

- **Data Analysis — Available.** Live border in blue, animated scan line, 3D
  knot emblem, status dot, chips (Clean & validate, Verified KPIs, Dashboards,
  Reports), footer CTA “Open workspace →”, meta “CSV · XLSX · JSON · PDF”.
- **Blog Generation — Coming soon.** Muted glass, indigo status chip, book
  emblem, chips (Evidence outlines, Grounded drafts, Citation trail, SEO ready),
  footer link “Get early access” → signup, meta “In development”.
- Blog Generation must remain **Coming soon** until the feature ships. Never
  present it as available or hide the status.

### Pipeline
Four steps on a shared hairline track: Ingest → Clean & validate → Analyze →
Publish. A gradient progress line scrubs with scroll
(`#1e40af → #38bdf8 → #bae6fd`). Nodes (46px circles) light up as they enter:
blue border, deep blue fill, blue glow. Each step has a number, serif title,
copy, and a small technical tag.

### Sample dashboard
A single large glass panel: file chip + “Sample data” + “Pipeline verified”
status, then three KPIs (Total Revenue $128,450; Cleaned Rows 14,290; AOV
$84.20) with badges, and a visualization with a segmented control:

- **3D** (default) — interactive `Chart3D`, draggable.
- **Line** — SVG area/line chart with path draw on scroll, glowing points.
- **Table** — four months with revenue, valid rows, net conversion.

A visually hidden paragraph describes the data for screen readers. Use
`aria-pressed` on the segmented buttons, not tab roles.

### Capability tiles
Six tiles, 3 × 2: Bring any file, Deterministic cleaning, Verified KPI engine,
Saved dashboards, Reports & exports, Grounded writing. Each has a CSS-3D glyph,
a corner index (`01`–`06`), serif title, and two-line description. Hover:
lift 4px, border brightens, blue ambient shadow.

### Trust panel
Full-width glass panel with a radial blue aurora at top-left and three points:
Evidence first, Traceable by default, No invented numbers. Circle check icons in
`--aqua`; serif titles; muted body.

### Final CTA
Feature panel with a top-centered blue radial glow, centered kicker “Ready to
dive in?”, display headline “Surface the answers hiding in your data.”, copy,
and the same primary/ghost action pair. Auth-aware label (“Start free” vs
“Continue analysis”).

### Footer
86px bar, hairline top, translucent abyss background, copyright in mist,
Privacy/Terms links. No newsletter form, no social icon row.

## Motion

All motion is GSAP-driven, seek-safe, and interruptible. `gsap` and
`ScrollTrigger` are registered once inside a `gsap.context()` scoped to the
page root and reverted on unmount.

**Intro timeline** (`power3.out`, 0.9s defaults): nav (y −26, fade) → eyebrow →
headline words (`yPercent: 118`, stagger 0.07) → hero copy → actions (stagger
0.1) → stats → scroll cue. Everything settles by ~2s.

**Scroll reveals:** `[data-reveal]` and `[data-reveal-group]` use
`fromTo(..., { y: 38–46, opacity: 0 })` with `once: true`, `start: "top 85–88%"`,
and `clearProps: "all"` so no transform residue is left after the reveal.

**Scrubbed:** pipeline progress `scaleX` (scrub 0.6s); chart path
`strokeDashoffset`; counters animate to target with tabular formatting; depth
meter maps page progress to 120–3880m.

**Pointer:** card tilt via `gsap.quickTo` (rotationX ±3.5°, rotationY ±4.5°,
translate ±4px, 0.6s); magnetic buttons (±14px × ±10px, 0.5s); glow coordinates
written as CSS variables. Pointer effects only bind when
`(pointer: fine)` matches.

**Rules:** animate `transform`, `opacity`, and CSS variables only; never animate
layout. No infinite animation on text. Pause all render loops when the tab is
hidden or the element leaves the viewport.

**Reduced motion:** when `prefers-reduced-motion: reduce` matches, the intro and
reveals are skipped, counters render final values, the chart path is fully
drawn, WebGL renders a single static frame, the scan line is hidden, and CSS
transitions collapse to 0.01ms.

## Accessibility

- One `h1` per page; sections labelled by `aria-labelledby`.
- The hero headline is a single accessible name; decorative word spans are
  `aria-hidden` so screen readers do not read fragmented words.
- Chart data is duplicated in `.sr-only` text and in the Table view.
- Agent cards that navigate are links with explicit `aria-label`s; the
  coming-soon card is an article, not a fake link.
- Status is conveyed by text (“Available”, “Coming soon”), never by color alone.
- Visible focus: 2px `--glow` outline with 3px offset on all interactive
  elements. Decorative canvases are `aria-hidden` and non-focusable.
- Hit targets ≥ 40px. Motion never gates content.

## Performance & Resilience

- DPR caps: scene 1.5, chart/emblems 1.75 — never uncapped.
- Animated counts: one full-screen scene + three bounded canvases. No new
  context per card.
- `IntersectionObserver` (threshold 0.3) controls chart/emblem loops;
  `visibilitychange` controls all loops.
- Every rig stores references and disposes geometry, materials, textures,
  sprites, renderer, and context on unmount (`forceContextLoss`).
- `ResizeObserver` updates camera aspect and renderer size without layout
  thrash.
- WebGL creation is wrapped in `try/catch`; failure sets
  `[data-fallback="true"]` and shows a CSS-only background.
- The home route ships roughly 199 kB page JS / 370 kB first load (build
  reference); keep additions under 20 kB gzipped unless they replace something.
- Verify with `npm run type-check`, `npm run lint`, `npm run build`, plus a
  headless pass at 1440px and 390px checking overflow, console errors, canvas
  pixels, and view toggles.

## Content & Voice

- Short, declarative sentences. No exclamation marks. No “revolutionary”,
  “unleash”, “supercharge”, or AI hype.
- Agent names are capitalized: **Data Analysis**, **Blog Generation**.
- The product promise is always evidence-based: cleaned → validated → analyzed
  → published, with a trace back to the source file.
- Numbers are concrete and consistent with the sample dataset (Jul $24.8k, Aug
  $29.4k, Sep $36.1k, Oct $38.1k; $128,450 revenue; 14,290 rows; $84.20 AOV).
- Blog Generation is always “Coming soon”, with “Get early access” as the only
  action.

## Implementation Map

| Concern | File |
| --- | --- |
| Page markup, content, GSAP | `frontend/src/features/marketing/HomeLandingPage.tsx` |
| Fixed WebGL ocean | `frontend/src/features/marketing/UnderwaterScene.tsx` |
| Interactive 3D bar chart | `frontend/src/features/marketing/Chart3D.tsx` |
| 3D agent emblems | `frontend/src/features/marketing/AgentEmblem3D.tsx` |
| Theme tokens + `.home-*` CSS | `frontend/src/app/globals.css` (`.home-page` block) |
| Auth shell, brand panel | `frontend/src/features/auth/AuthPageShell.tsx` |
| Login, signup, reset screens | `frontend/src/features/auth/LoginPage.tsx`, `SignupPage.tsx`, `frontend/src/app/forgot-password/page.tsx` |
| Theme tokens + `.auth-*` CSS | `frontend/src/features/auth/auth-ui.css` |
| Workspace shell, nav, ocean mount | `frontend/src/features/workspace/WorkspaceShell.tsx` |
| Workspace ambient ocean | `frontend/src/features/workspace/WorkspaceOcean.tsx` |
| Workspace 3D emblems | `frontend/src/features/workspace/WorkspaceEmblem3D.tsx` |
| Workspace GSAP choreography | `frontend/src/features/workspace/useWorkspaceMotion.ts` |
| Theme tokens + `.workspace-*` / `.ws-*` CSS | `frontend/src/app/globals.css` (final block) |
| Favicon / app icon | `frontend/src/app/icon.svg` |
| Route entry | `frontend/src/app/page.tsx` |

**Class naming.** Home styles are prefixed `.home-` and live in the `.home-page`
block of `globals.css`; auth styles use `.auth-*` in
`frontend/src/features/auth/auth-ui.css`; app styles use `.workspace-*` / `.ws-*`
in the final `globals.css` block. Keep the three systems separate — new home UI
extends `.home-*`, new auth UI extends `.auth-*`, new app UI extends `.ws-*`, and
none borrows another surface's component classes.

## Do / Don't

**Do**
- Keep the page 85% navy; let blue mean “act” or “verified”.
- Use one WebGL scene for the world and small bounded canvases for focal 3D.
- Pair every gradient with a 1px border so glass reads as a surface.
- Use Newsreader for feeling, Plus Jakarta Sans for function.
- Test with reduced motion, keyboard-only, and a 390px viewport.

**Don't**
- Don't reintroduce teal, mint, or warm paper into the home page.
- Don't add a canvas per card or per section.
- Don't animate `top`, `left`, `width`, or `height`.
- Don't use pure black shadows or white text at 100% for body copy.
- Don't market Blog Generation as available before it ships.
- Don't copy `.home-*` styles into the workspace or auth screens.
