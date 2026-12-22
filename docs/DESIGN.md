# ContextOS design

How ContextOS looks, why, and the rules for building new screens. The tokens
live in `frontend/src/index.css`, the shared components in
`frontend/src/components/ui.tsx` and Kubo in `frontend/src/components/Kubo.tsx`.
The design brief, with the Figma file, is [KUBO.md](KUBO.md); architecture is in
[ARCHITECTURE.md](ARCHITECTURE.md), plans in [PLAN.md](PLAN.md).

## 1. The idea

**v2, the Robot UI**, built on 30 November 2026: the layout of the Claude app
(a sidebar, a chat-first Home with one big message box, a row of recent cards)
in the colours of Kubo, the app's TV-headed robot. Screen black, shell grey,
eye white and one mint glow, nothing else. Light mode is Kubo's shell, dark
mode its screen; the app follows the system setting.

**The signature** is the pixel Kubo: a 20 × 16 pixel robot that sits on the
message box and shows what the app is doing (section 7), the way a small
Claude works in the Claude app. Kubo's black screen is the other shape that
repeats: the previews on Home's cards, "Kubo says" and the placeholder pages
are dark screens in a grey bezel, in both modes, with small mono readouts.

The cream and colour-card look it replaced (October 2026) is in git history
(`c806f1a`).

## 2. Colour

| Role | Light | Dark | Classes |
|---|---|---|---|
| Page | `#EEF1F5` | `#131518` | set on `body` (`stone-100`, `stone-950`) |
| Sidebar | `#E2E6EB` | `#0B0D10` | `bg-sidebar` |
| Card | `#FFFFFF` | `#1B1E21` | `bg-stone-50 dark:bg-stone-900` |
| Raised (message box, your bubbles) | white at 95% | `#23272B` at 90% | `bg-stone-50/95 dark:bg-stone-800/90` |
| Border | `#CBD1D7` | `#23272B` to `#2C3135` | `border-stone-300`, `dark:border-stone-800` or `-700` |
| Main text | `#1B1E21` | `#EEF1F5` | `text-stone-900`, or nothing (the body sets it) |
| Secondary text | `#4B5258` | `#A3A9AE` | `text-stone-500` (switches by itself) |
| Quiet text | `#5B6166` | `#8D949A` | `text-stone-400` (switches by itself) |
| Screen | `#16191C` | `#0B0D10` | `bg-screen`, dark in both modes |
| Glow | `#7CF9E1` | `#7CF9E1` | `bg-glow`: Send, the avatar, the Dashboard's greeting band, the main button in dark mode |
| Glow, soft | `#D6FDF5` | mint at 16% | `bg-glow-soft`: the mic while it listens, accent badges |
| Accent | `#0B6E5F` | `#7CF9E1` | `text-accent`: links, small mint text, the focus ring (switches by itself) |

Tailwind's `stone` scale is re-tuned to Kubo's greys, and the status scales to
the palette: `emerald` is mint (good), `amber` amber (warn), `red` coral (bad).
`red-600` and `emerald-600` lighten in dark mode by themselves. Badges and
notices pair a `50` background with `700` to `900` text, and `950` with `200` or
`300` in dark mode.

The pixel Kubo has its own variables (`--kubo-shell`, `-shade`, `-screen`,
`-eye`, `-glow`, `-blush`, `-laptop`), with a lighter shell in dark mode so it
stands out on the dark page.

Rules:

- Mint is the only accent. Fill with `glow` and put ink on it (never white);
  write with `text-accent`. Raw `glow` as text belongs on the screen only (on
  white it is 1.3:1).
- On the screen: `stone-100` for the main text, `stone-300` for the rest,
  `text-glow` for readouts, `amber-300` for warnings.
- Status colours are for status only.
- Every text and background pair meets WCAG AA (4.5:1). 70 pairs were measured
  in both modes on 30 November 2026, the lowest 4.89:1 (quiet text on a raised
  box in dark mode). Check any new pair before using it, and keep quiet text
  off hover backgrounds.

## 3. Type

- **Gabarito** (display) for page titles (`font-display text-3xl sm:text-4xl
  font-bold tracking-tight`), Home's greeting, card headings and big numbers
  (with `tabular-nums`).
- **Figtree** for everything else; chat messages are 15px.
- **JetBrains Mono** for screen readouts (`Readout`: 11px, uppercase, tracked
  out, like "NEXT DEADLINE" and "KUBO SAYS") and for file names and paths.
- All three are bundled (`@fontsource-variable/*`, 5.3.0), so they work offline
  and nothing is requested from Google.

## 4. Shape

- Tailwind's radius scale is re-tuned, calmer than v1: `md` 8px, `lg` 10px
  (buttons, sidebar rows), `xl` 14px (inputs, notices), `2xl` 18px (cards, the
  message box), `3xl` 24px (screen cards, the Dashboard's bands). Badges and
  chips are pills.
- Screen cards sit in a 6px grey bezel (`border-[6px] border-stone-300`,
  `dark:border-stone-700`): Kubo's TV frame.
- Flat surfaces. Only floating things get a shadow: the message box, the
  corner Kubo and its chat panel, the phone drawer, and the current sidebar row
  in light mode.

## 5. Components

Paths are under `frontend/src/`.

| Component | Where | Use |
|---|---|---|
| `Card` | `components/ui.tsx` | `tone`: card (default), screen, glow, shell. `pad={false}` for lists that run edge to edge; never set padding through `className`, because Tailwind does not let class order decide which class wins |
| `Button` | `components/ui.tsx` | `variant`: primary (ink; mint in dark mode), secondary (outlined), ghost, danger |
| `Badge` | `components/ui.tsx` | `tone`: neutral, good, warn, bad, accent |
| `Notice` | `components/ui.tsx` | `tone`: info, warn, bad |
| `Readout` | `components/ui.tsx` | small mono capitals for labels on a screen |
| `ArrowCircle` | `components/ui.tsx` | the round arrow that marks something you can open; inside a link with the `group` class; `light` on dark backgrounds |
| `SubjectDot`, `inputClass` | `components/ui.tsx` | a subject's colour; rounded inputs with an accent focus ring |
| `KuboGlyph` | `components/Kubo.tsx` | Kubo's still head: beside its replies, the wordmark and the greeting |
| `PixelKubo` | `components/Kubo.tsx` | the moving pixel Kubo: `state` (idle, working, listening, happy, sleepy) and `scale` |
| `KuboCard` | `components/Kubo.tsx` | "Kubo says": the briefing on a screen card |
| `MessageBox` | `components/MessageBox.tsx` | the one message box (Home, Chat, the corner panel), with Kubo perched on it, the voice switch, the mic and Send |
| `ChatPanel` | `components/ChatPanel.tsx` | the conversation; `compact` in the corner panel |
| `Sidebar` | `components/Sidebar.tsx` | the navigation, on wide screens and in the phone drawer |
| `Page` | `components/Page.tsx` | each page's title and subtitle; `ComingSoon` for a later phase's page |
| `Band` | `pages/Dashboard.tsx` | the Dashboard's stack (glow, card, shell, screen); Dashboard only |
| `FolderPicker` | `components/organize/FolderPicker.tsx` | the folders Kubo looks in: its suggestions as a ticked list, and a way to walk to any other. On Organize and in Settings. A `fieldset` needs `min-w-0`, or one long path makes the page scroll sideways on phones |
| `PlanFolder`, `PlanRow` | `components/organize/` | the plan: a card per subject, tinted with the subject's colour, that opens and closes; a row per file with its new name, its kind, "sure" or "check this", the old name and why it goes there. Edit opens a form in the row |
| `LeftFiles`, `Learned` | `components/organize/` | the files left where they are, each with the reason and "Bring back"; what Kubo has learned, on a screen card, with the switch for asking the AI |
| `ErrorBoundary` | `components/ErrorBoundary.tsx` | wraps each independent part (`area`: page, part, panel; `label` names it in the log). A part that fails shows the red error card ("This part didn't load", Try again, Copy details) and the rest keeps working |
| `Toaster`, `toast()` | `components/Toaster.tsx`, `lib/toast.ts` | short messages at the top for a failure with no other place to show it; drawn once, in `Layout` |
| `buttonClass` | `components/buttonStyles.ts` | a button's look for a link that acts as one (a download) |
| icons | `components/icons.tsx` | 24px stroke icons drawn for the app, coloured by `currentColor` |

## 6. Layout

- **Wide screens** (768px and up): a 288px sidebar, full height: the wordmark,
  Ask Kubo (Home), Chat, the pages, your subjects (each opens Files filtered
  to it), your last four questions under Recent, and you with Settings at the
  bottom.
- **Phones:** a top bar (menu, wordmark, new question) and the same sidebar as
  a drawer. Escape, the backdrop or any link closes it.
- **Home:** the greeting over a faint mint glow, the message box with Kubo on
  it, two chips under it (the AI model and voice), then "Coming up for you":
  the next deadline, the files to sort and the last chat, as cards with a
  screen preview. One column on phones. A question asked here opens Chat and
  is sent once.
- **Chat:** the conversation in a 48rem column, the message box at the bottom.
- **Every other page:** Kubo waits in the bottom-right corner and opens the
  chat as a panel (full screen on phones). Pages are at most 72rem wide
  (`max-w-6xl`); the Dashboard splits into two columns from 1024px.
- A grid holding truncated text needs `grid-cols-1` (`minmax(0, 1fr)`) on
  phones, and long paths wrap (`break-all`) or truncate; otherwise the page
  scrolls sideways.

## 7. Motion: the pixel Kubo

| State | When | Loop |
|---|---|---|
| idle | nothing is happening | blinks every 2.6 s |
| working | Kubo is answering | types on a tiny laptop, a frame every 180 ms |
| listening | the mic is on | sound waves beside its head pulse |
| happy | a command worked | ^ ^ eyes and blush for 1.6 s, then idle |
| sleepy | two minutes with nothing typed or said | a Z rises and falls every 800 ms; typing, sending or the mic wakes it |

The frames are rows of letters in `lib/pixelKubo.ts`, drawn as SVG rectangles;
each loop swaps two frames with CSS `step-end` keyframes in `index.css`. Only
one Kubo moves at a time: the perched one on Home and Chat, the corner one
everywhere else. Replies carry the still glyph.

Otherwise: the Dashboard's bands rise in one after another (`animate-rise`,
80ms apart), the phone drawer slides in, and cards lift slightly on hover. All
of it is `motion-safe`, and with reduced motion Kubo shows a still frame.

## 8. Accessibility

- AA contrast for all text (section 2).
- A visible focus ring: a 3px accent outline on `:focus-visible`.
- `prefers-reduced-motion` is respected.
- Kubo is decorative (`aria-hidden`) unless given a `title`; the corner button
  is labelled "Talk to Kubo". The phone drawer is a modal dialog. Action chips
  say "Done:" or "Failed:" to screen readers.
- No sideways scrolling at 375px on any page (checked on 30 November 2026).

## 9. Building a new screen

1. Start from `Page` with a short title and a one-line subtitle.
2. Put content on cards. Use a screen card where Kubo speaks or for a preview,
   and at most one glow element per area.
3. Show counts as big Gabarito numbers with a short label; label things on a
   screen with `Readout`.
4. Put the main action on a primary button; at most one per area.
5. Before it is done: look at it in light and dark mode at 375px and 1440px,
   tab through it with the keyboard, and check the contrast of any new pair.
