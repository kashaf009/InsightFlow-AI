---
name: Calm Editorial Intelligence
colors:
  surface: '#faf9f3'
  surface-dim: '#dbdad4'
  surface-bright: '#faf9f3'
  surface-container-lowest: '#ffffff'
  surface-container-low: '#f5f4ee'
  surface-container: '#efeee8'
  surface-container-high: '#e9e8e2'
  surface-container-highest: '#e3e3dd'
  on-surface: '#1b1c19'
  on-surface-variant: '#414943'
  inverse-surface: '#30312d'
  inverse-on-surface: '#f2f1eb'
  outline: '#717973'
  outline-variant: '#c1c8c1'
  surface-tint: '#3d6751'
  primary: '#2f5844'
  on-primary: '#ffffff'
  primary-container: '#47715b'
  on-primary-container: '#c5f3d8'
  inverse-primary: '#a3d1b6'
  secondary: '#4f6356'
  on-secondary: '#ffffff'
  secondary-container: '#d2e8d8'
  on-secondary-container: '#55695c'
  tertiary: '#932a22'
  on-tertiary: '#ffffff'
  tertiary-container: '#b44237'
  on-tertiary-container: '#ffe2de'
  error: '#ba1a1a'
  on-error: '#ffffff'
  error-container: '#ffdad6'
  on-error-container: '#93000a'
  primary-fixed: '#bfedd2'
  primary-fixed-dim: '#a3d1b6'
  on-primary-fixed: '#002113'
  on-primary-fixed-variant: '#254f3b'
  secondary-fixed: '#d2e8d8'
  secondary-fixed-dim: '#b6ccbd'
  on-secondary-fixed: '#0d1f16'
  on-secondary-fixed-variant: '#384b3f'
  tertiary-fixed: '#ffdad5'
  tertiary-fixed-dim: '#ffb4aa'
  on-tertiary-fixed: '#410001'
  on-tertiary-fixed-variant: '#86211a'
  background: '#faf9f3'
  on-background: '#1b1c19'
  surface-variant: '#e3e3dd'
typography:
  headline-xl:
    fontFamily: Newsreader
    fontSize: 32px
    fontWeight: '400'
    lineHeight: 40px
    letterSpacing: -0.02em
  headline-xl-mobile:
    fontFamily: Newsreader
    fontSize: 26px
    fontWeight: '400'
    lineHeight: 34px
    letterSpacing: -0.015em
  headline-md:
    fontFamily: Newsreader
    fontSize: 28px
    fontWeight: '400'
    lineHeight: 36px
    letterSpacing: -0.01em
  title-sm:
    fontFamily: Newsreader
    fontSize: 20px
    fontWeight: '500'
    lineHeight: 28px
    letterSpacing: -0.01em
  body-lg:
    fontFamily: Plus Jakarta Sans
    fontSize: 16px
    fontWeight: '400'
    lineHeight: 26px
    letterSpacing: -0.005em
  body-lg-medium:
    fontFamily: Plus Jakarta Sans
    fontSize: 16px
    fontWeight: '600'
    lineHeight: 26px
    letterSpacing: -0.005em
  body-md:
    fontFamily: Plus Jakarta Sans
    fontSize: 14px
    fontWeight: '400'
    lineHeight: 22px
    letterSpacing: 0em
  body-md-semibold:
    fontFamily: Plus Jakarta Sans
    fontSize: 14px
    fontWeight: '600'
    lineHeight: 22px
    letterSpacing: 0em
  label-md:
    fontFamily: Plus Jakarta Sans
    fontSize: 13px
    fontWeight: '500'
    lineHeight: 18px
    letterSpacing: 0.01em
  caption-sm:
    fontFamily: Plus Jakarta Sans
    fontSize: 12px
    fontWeight: '400'
    lineHeight: 16px
    letterSpacing: 0.02em
  caption-sm-medium:
    fontFamily: Plus Jakarta Sans
    fontSize: 12px
    fontWeight: '500'
    lineHeight: 16px
    letterSpacing: 0.02em
rounded:
  sm: 0.25rem
  DEFAULT: 0.5rem
  md: 0.75rem
  lg: 1rem
  xl: 1.5rem
  full: 9999px
spacing:
  gutter: 1.5rem
  gutter-sm: 1rem
  margin: 2rem
  margin-mobile: 1.25rem
  space-xs: 0.25rem
  space-sm: 0.5rem
  space-md: 1rem
  space-lg: 1.5rem
  space-xl: 2rem
---

> **Deep Current exception.** The marketing home page (`/`) and the
> authenticated app surfaces (`/chat`, `/dashboards`, `/reports`) use the undersea
> **Deep Current** theme documented in
> [`DESIGN_HOME_UNDERSEA.md`](./DESIGN_HOME_UNDERSEA.md). This file continues to
> govern the auth screens (`/login`, `/signup`, `/forgot-password`,
> `/auth/callback`) and the underlying editorial type system.

## Brand & Style

This design system is engineered for sophisticated sales and revenue teams who need clarity over sensory noise. The aesthetic bridges high-end financial journalism and modern computational precision—an antidote to over-saturated, hyper-stimulating enterprise dashboards.

The visual tone is literary, methodical, and serene. It deliberately draws upon modern editorial minimalism and traditional print publishing: generous warm-paper negative space, quiet hairline rules, and deep botanical ink tones. Users should feel an immediate sense of unhurried command, mental quietude, and intellectual rigor. Visual clutter, gratuitous gradients, and high-frequency animations are strictly barred in favor of typographic composure, structural whitespace, and exact information density.

## Colors

The palette references tactile materials: archival paper, botanical fountain pen ink, and muted horticultural green.

- **Background (Paper / Canvas):** `#f4f3ed` provides a warm, low-glare foundation that reduces eye fatigue across intensive analytical sessions.
- **Surface (Card / Overlay):** `#ffffff` provides crisp, clean focal plains atop the paper canvas.
- **Primary Ink (Text / High Emphases):** `#142019` is a deeply pigmented forest-black, softer and richer than pitch `#000000`.
- **Muted Ink (Subtext / Captions):** `#637067` maintains strict legibility while receding behind primary figures.
- **Primary Action (Moss):** `#47715b` (hover state: `#3b5f4c`, active: `#314f3f`) is reserved for high-intent focal triggers.
- **Accent & Selection (Mint):** `#d9efdf` serves as a gentle highlight for selected rows, positive deltas, and badge backdrops, paired with `#2e5540` for interior typography and borders.
- **Destructive & Error (Coral):** `#d95d50` signals anomalies, risk, or irreversible changes, supported by `#fdf0ee` for soft warning surfaces.
- **Structural Lines (Rules & Borders):** `#e3e2d8` delivers subtle physical boundaries without fragmenting the canvas.

## Typography

The typography unites literary editorial gravity with metric legibility.

- **Headlines & Titles:** Set in **Newsreader**. Titles convey an archival, human perspective that softens analytical austerity. Titles should use regular (400) or medium (500) weights with subtle negative tracking.
- **Body, UI, & Data Displays:** Set in **Plus Jakarta Sans**. Data grids, controls, navigational items, and body text leverage its open apertures and disciplined geometry for legibility at micro scales. Tabular figures (`tnum`) must be enforced for numeric metrics, fiscal amounts, and percentages.
- **Hierarchical Discipline:** Restrict typography to three core tiers per screen:
  1. *Title Tier* (`headline-xl`, `headline-md`): Reserved for screen headers and narrative executive summaries.
  2. *Body Tier* (`body-lg`, `body-md`): Applied across contextual narratives, cell data, field inputs, and navigation.
  3. *Small/Caption Tier* (`label-md`, `caption-sm`): Applied to column identifiers, breadcrumbs, status tags, and metadata notes.

## Layout & Spacing

The layout is grounded by a rigid 1100px maximum content envelope, centered deliberately to preserve focus and reading ease.

- **Grid Architecture:** An adaptive 12-column grid within the centered 1100px content stage. Column gutters sit at 24px (`1.5rem`), scaling down to 16px (`1rem`) on compact views.
- **Shell Structure:** A persistent fixed left rail (240px wide) anchors global orientation. The primary workspace scrolls independently within the canvas envelope.
- **Breakpoints:**
  - *Desktop (≥ 1280px):* Full 240px vertical sidebar with an 1100px centered canvas, flanked by natural paper margins.
  - *Tablet (768px – 1279px):* Rail collapses to an icon-only dock (64px width); content expands fluidly to a maximum width of 100% minus 32px margins.
  - *Mobile (< 768px):* Top bar with sheet-drawer navigation; cards adapt to single-column stacking with 20px padding and 16px gutters.
- **Rhythm:** Spacing follows an intentional base-8 rhythm. Outer layout gaps maintain comfortable breathing room, prioritizing generous space over compact line packing.

## Elevation & Depth

Depth is established primarily through tonal separation and hairline boundaries rather than high-contrast dropshadows.

- **Baseline Plane:** The canvas sits at `#f4f3ed`.
- **Raised Surfaces (Cards):** Resting at zero elevation with a pure `#ffffff` fill, delimited by a crisp 1px hairline border in `#e3e2d8`, and grounded by a single ambient whisper shadow: `0 1px 3px rgba(20, 32, 25, 0.04)`.
- **Flyouts, Dropdowns, & Popovers:** Maintain the white surface and 1px `#e3e2d8` perimeter, elevated by a disciplined double-shadow structure: `0 4px 12px rgba(20, 32, 25, 0.06), 0 1px 2px rgba(20, 32, 25, 0.04)`.
- **Floating Overlays & Modals:** Backed by an ink scrim with subtle blur (`#142019` at 28% opacity with `backdrop-filter: blur(2px)`), featuring a crisp white card container elevated at `0 12px 32px rgba(20, 32, 25, 0.08)`.
- **Prohibition:** Harsh directional shadows, multiple elevation tiers within a single view, and nested card surfaces are strictly prohibited.

## Shapes

The design system maintains an architectural, tailored softness that rejects both austere brutalist corners and toy-like pill geometries.

- **Cards & Data Panels:** Standardized at `rounded-xl` (12px / 0.75rem). This curvature provides sufficient warmth without softening into an informal silhouette.
- **Interactive Controls (Buttons, Inputs, Selectors):** Standardized at `rounded-md` (8px / 0.5rem), producing crisp, confident operational targets.
- **Tags, Badges, & Chips:** Bounded at 4px (`rounded-sm`) to preserve an archival catalog aesthetic, deliberately avoiding fully rounded capsules.
- **Dividers & Rules:** 1px stroke solid horizontal and vertical hairlines (`#e3e2d8`), flat-capped without drop shadows or bevels.

## Components

### Buttons
- **Primary CTA (Strict Limit: Exactly one per screen):** Solid Moss Green (`#47715b`), high-contrast white text (`#ffffff`), 8px border-radius, font size 14px (`body-md-semibold`), 10px vertical by 18px horizontal padding. Hover state: `#3b5f4c`. Focus: 2px offset ring in `#47715b`.
- **Secondary Actions:** White or transparent backdrop with a 1px `#e3e2d8` border, `#142019` ink text. Hover state: Background shifts to `#f4f3ed` with text deepening to `#142019`.
- **Ghost Actions & Links:** No border, `#637067` text. Hover state: `#142019` with a subtle 1px underline positioned 4px below the baseline.
- **Destructive Button:** Solid Coral (`#d95d50`) with white text, or ghost coral text on a `#fdf0ee` fill.

### Cards & Panels
- **Structure:** Pristine `#ffffff` surface, 1px `#e3e2d8` hairline stroke, 12px corner radius, and subtle ambient shadow (`0 1px 3px rgba(20, 32, 25, 0.04)`).
- **Padding:** Unconditional 32px (`2rem`) uniform inner padding.
- **Nesting Rule:** Cards must **never** be nested inside other cards. Complex multi-metric layouts use divider rules (`#e3e2d8`) or soft background bands (`#f4f3ed`) within a single card.

### Navigation & Frame Architecture
- **Sidebar Rail:** Positioned on the left, 240px wide, `#f4f3ed` background with a 1px right border (`#e3e2d8`).
- **Sidebar Structure:** Constrained to exactly five primary navigation items:
  1. *Projects*
  2. *Datasets*
  3. *Analysis*
  4. *Dashboards*
  5. *Reports*
- **Navigation Item States:** Inactive items display `#637067` text; active item displays `#142019` text, weight 600, with a 6px diameter moss dot indicator and an unobtrusive `#ffffff` pill background.
- **Top Utilities:** Right-aligned header containing an understated, typographic user profile menu exposing *Settings* and *History*.

### Data Inputs & Field Controls
- **Input Fields:** `#ffffff` surface, 1px `#e3e2d8` border, 8px border-radius, 14px typography, 10px 14px padding.
- **States:** Focus replaces border with `#47715b` without glowing shadows. Invalid inputs use a 1px `#d95d50` border and display an error note below in 12px coral typography.
- **Checkboxes & Radios:** 16px square/circle with a 1px `#637067` stroke. Checked state: Solid `#47715b` with a crisp white tick or dot.

### Data Tables
- **Header:** `#f4f3ed` or clear surface, 12px uppercase medium text in `#637067`, letter-spacing `0.04em`, bottom 1px `#e3e2d8` border.
- **Rows:** Alternating rows remain plain `#ffffff`; hover row changes subtly to `#faf9f5`. Active/Selected row uses `#d9efdf` at 40% opacity with a solid 2px `#2e5540` left indicator.
- **Cells:** 14px tabular numbers (`font-variant-numeric: tabular-nums`), 16px vertical cell padding for generous legibility.

### Badges, Status Chips, & Indicators
- **Positive / Health Indicator:** Mint background (`#d9efdf`), forest green text (`#2e5540`), 4px radius, 4px 8px padding, 12px medium weight.
- **Neutral Status Chip:** `#f4f3ed` background, `#637067` text, 1px `#e3e2d8` border.
- **Warning / Alert Chip:** Coral soft background (`#fdf0ee`), coral text (`#d95d50`), 1px `#fadcd9` border.
