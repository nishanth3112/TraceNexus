# Trace Nexus design system

The web app (`apps/web`) has one dark theme. Colour is kept for meaning: three accent colours each
mark one kind of state, and everything else is neutral. Motion confirms a change (a check that
pops in, a bar that grows to its value) and is off entirely when the operating system asks for
reduced motion.

Source of truth: colours and fonts in `apps/web/src/index.css`, motion tokens in
`apps/web/src/lib/motion.ts`. Change them there, then here.

## Colour

### Surfaces and text

| Role | Token | Value | Used for |
|---|---|---|---|
| Background | `--background` | `#0C0D0F` | Page |
| Card, popover | `--card`, `--popover` | `#131519` | Cards, menus |
| Raised surface | `--secondary`, `--muted` | `#1A1D22` | Chips, tracks, chat bubbles |
| Border, input | `--border`, `--input` | `#1F2227` | Card and field outlines |
| Strong border | `--border-strong` | `#2A2E35` | Active nav item, outlined chips |
| Text | `--foreground` | `#ECEDEE` | Body text and headings |
| Secondary text | `--muted-foreground` | `#9BA1A9` | Labels, descriptions |
| Faint label | `--faint` | `#7D838B` | 12 px minimum, on background or cards only |
| Primary button | `--primary` / `--primary-foreground` | `#ECEDEE` on `#0C0D0F` | One main action per view |
| Focus ring | `--ring` | `#7CC4FF` | Keyboard focus on every control |

### Semantic accents

Each accent has one meaning. Don't use them for decoration.

| Token | Value | Means | Examples |
|---|---|---|---|
| `signal` | `#FF7A1A`, text on it `#1A0E05` | High risk, list hits, money at risk | High-risk chip, Sanctioned and Scam chips, Escalate, the flagged transfer amount, factors that raise risk |
| `amber` | `#F5B83D` | Medium risk, awaiting review | Medium-risk chip (outline), Awaiting review chip (12% tint), Monitor, fallback calls |
| `ice` | `#7CC4FF` | Agents working, progress, approved, citations, links | Running chip with spinner, agent checks, progress bars, Approved, evidence chips, Etherscan links |

### Chips

| Chip | Style |
|---|---|
| Risk: High / Medium / Low / Unscored | solid signal / amber outline / muted fill / muted outline |
| Status: queued / running / awaiting review / approved / rejected / failed | muted outline / ice tint and spinner / amber tint / solid ice / muted / muted |
| Recommendation: escalate / monitor / close / insufficient evidence | solid signal / amber outline / muted / muted outline |

### Contrast (WCAG 2.2, text needs 4.5:1)

| Pair | Ratio |
|---|---|
| Text on card | 15.6:1 |
| Secondary text on card / on raised surface | 7.0:1 / 6.5:1 |
| Faint label on background / on card | 5.1:1 / 4.8:1 |
| Faint label on raised surface | 4.4:1: fails, so faint labels never go there |
| Text on signal | 7.3:1 |
| Amber on card / on its 12% tint | 10.3:1 / 8.1:1 |
| Ice on card / on its 12% tint | 9.8:1 / 7.8:1 |
| Background-coloured text on solid ice | 10.4:1 |

## Type

All fonts are self-hosted with fontsource; nothing loads from a font CDN.

| Font | Weight | Used for |
|---|---|---|
| Space Grotesk | 600 | Page titles (30 px, letter-spacing −0.02em) and KPI numbers (tabular figures) |
| Geist | variable | All interface text, 14 px base |
| Geist Mono | variable | Every address, hash, amount, score, cost and latency |

## Controls

- Primary and decision buttons (Approve, Reject, Start investigation, Sign in, chat Send) are at
  least 44 px tall.
- Compact controls (filter chips, table actions, toggles) stay at 32–36 px, above WCAG 2.2's 24 px
  minimum target size, so tables and the filter bar stay dense.
- Every control shows the ice focus ring on keyboard focus.

## Motion

Use only these tokens. Animate transform and opacity only; the one exception is the score ring,
which draws its arc through `stroke-dashoffset`.

| Token | Value | Used for |
|---|---|---|
| `spring.panel` | spring, stiffness 260, damping 30 | Sections, drawers, progress bars, chart bars, the score ring |
| `spring.snap` | spring, stiffness 420, damping 32 | Buttons, chips, toggles, chat bubbles, the agent check |
| `enter` | opacity 0 → 1, y 10 px → 0 | Pages, evidence cards, table rows, audit rows, decision confirmation |
| Stagger | 0.04 s between items, at most 8 items | Evidence cards, transaction rows |
| `press` | hover y −1 px, tap scale 0.97, `spring.snap` | Defined for pressable controls; not applied yet (buttons keep shadcn's CSS press) |
| List insert | `AnimatePresence initial={false}`, `layout` on rows keyed by id | Latest transfers, audit log |
| Chat bubble | `enter` with `spring.snap`, keyed by position, no `layout` (chat only grows) | Chat |
| Count-up | 0.9 s, ease-out; from the old value to the new one when polled data changes | KPI numbers |
| Drawer exit | 0.15 s | Address risk panel (enters with `spring.panel`, leaves faster) |

Only status indicators loop: the live-ingestion dot (ice when live, amber in replay), the running
spinner, and the chat typing dots.

### Reduced motion

When the operating system asks for reduced motion, nothing slides, scales, fades or counts:

- `<MotionConfig reducedMotion="user">` stops transform and layout animations.
- `usePrefersReducedMotion()` follows the OS setting live; Motion's own hook reads it once. When
  it's on, `enter()` renders elements in place, count-ups show the final number, the score ring
  draws at its value, and the drawer appears and closes without animating.
- A CSS rule stops CSS animations and transitions, including the spinner, the live dot and shadcn
  popovers.

## What the UI never does

- It shows only data the API returns. A derived value (an agent's duration from its own start and
  finish events, a model's share of calls) is computed from returned fields, never invented.
- It doesn't change who can do what. A viewer never sees decision controls.
