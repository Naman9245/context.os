# Kubo: the robot theme

**Status:** designed in Figma on 30 November 2026 and built in the app the same
day. The app's look is now **v2, the Robot UI** (section 2): the Claude app's
layout in Kubo's own colours, with a small pixel Kubo that sits on the message
box and works. The assistant is called Kubo everywhere. What was built, and what
is left (mainly the 3D Kubo), is in the build plan (section 11); the rules for
the built UI are in [DESIGN.md](DESIGN.md). v1, a pastel glass look, came first
the same day and is kept for comparison (sections 5 to 7).

- **Figma file:** [ContextOS - Kubo robot theme](https://www.figma.com/design/e3V0HbsOjVmCS1j99mEXqP),
  with pages Cover, Screens v2 · Robot, Kubo, Foundations, Components,
  Screens v1 · Glass, Interactions and Notes.
- **Mascot files:** `tv_robot_animated.glb` and `tv_robot_5_emotions.glb`, each
  with a Blender script. They are not in the repo yet (see the build plan).

![The v2 cover in Figma](kubo/v2-cover.webp)

## 1. What was decided

| Decision | Detail |
|---|---|
| The assistant becomes **Kubo** | A small robot with an old TV for a head. Kubo replaces Khushi everywhere: chat, greetings, notifications and voice. |
| The look (v2) | The Claude app's layout (sidebar, centred greeting, one big message box, recent cards) in Kubo's colours: screen black, shell grey, eye white and one mint glow. |
| A desk-pet Kubo | A pixel-art Kubo sits on the message box and shows what the app is doing: blinking, typing on a laptop, listening, sleeping. |
| Light and dark | One set of Figma variables with two modes: Dark is Kubo's screen, Light is Kubo's shell. |
| Type | Gabarito and Figtree stay. JetBrains Mono is added for small "screen readouts", bundled through fontsource like the others, never loaded from Google. |

## 2. v2: the Robot UI (current direction)

Asked for after v1: the layout of the Claude app, in the robot's own colours,
with a small Kubo working on it the way the little Claude sits in the Claude
app. It lives on the **Screens v2 · Robot** page, with notes on the Notes page.

![Home, dark: Kubo sits on the message box](kubo/v2-home-dark.webp)

### Layout

- **Sidebar:** New chat, Search, the app's pages (Dashboard, Organize, Files,
  Assignments, Progress), your subjects (like Claude's pinned projects), recent
  chats, and you at the bottom with Settings.
- **Home is chat-first:** "Good afternoon, Naman" over a faint mint screen-glow,
  one big message box with Kubo on it, pickers under it ("Subject or folder",
  "Gemini · fast", "Voice on"), and a "Coming up for you" row of cards with
  dark screen previews (a task, the files to sort, a recent chat).
- **Chat:** your messages in raised bubbles on the right; Kubo's replies as
  plain text beside the still Kubo glyph, each with a chip saying what Kubo
  actually did ("Opened Module3_final.pdf", "Checked your 3 open tasks").
- **Phone:** the same home in one column, with a menu button for the sidebar and
  cards that scroll sideways.

![The subject picker open: Kubo hops onto the menu](kubo/v2-subject-menu.webp)

![Chat, dark: Kubo types while it works and Send turns into Stop](kubo/v2-chat-dark.webp)

### Colours, only from Kubo

A new **Robot** collection (28 variables) sits beside v1's Theme collection.
Each variable's code syntax in Figma reads like `var(--robot-bg-app)`; in the
code they became Tailwind tokens instead (section 10), so existing classes kept
working.

| Variable | Dark (Kubo's screen) | Light (Kubo's shell) |
|---|---|---|
| `bg/app` | `#131518` | `#EEF1F5` |
| `bg/sidebar` | `#0B0D10` | `#E2E6EB` |
| `surface/card` | `#1B1E21` | `#FFFFFF` |
| `surface/raised` | `#23272B` | `#FFFFFF` |
| `surface/raised-glass` (message box) | `#23272B` at 88% | white at 82% |
| `surface/preview` (card screens) | `#0B0D10` | `#16191C` |
| `border/subtle` | `#2C3135` | `#CBD1D7` |
| `text/primary` | `#F7F8FA` | `#0B0D10` |
| `text/secondary` | `#A3A9AE` | `#4B5258` |
| `text/muted` | `#8D949A` | `#5B6166` |
| `accent/fill` (Send, avatar) | `#7CF9E1` | `#7CF9E1` |
| `accent/text` | `#7CF9E1` | `#0B6E5F` |
| `kubo/pixel-shell` | `#CBD1D7` | `#A3A9AE` |

Glass is kept to the message box and menus (blur 16, a soft shadow and a 1 px
top highlight: effect styles Robot/Raised and Robot/Menu).

![Home, light: the same screen in Kubo's shell colours](kubo/v2-home-light.webp)

### Pixel Kubo, the desk pet

![The eight pixel frames: Idle, Blink, Happy, Listening, Working 1 and 2, Sleepy 1 and 2](kubo/v2-pixel-kubo.webp)

Drawn from the 3D model on a 20 x 16 grid of 3 px pixels: the TV head with ear
pads, the black screen, two white eyes, a small body and feet. Its colours are
the `kubo/pixel-*` variables, so it follows the mode.

| Frame | When | Moves (Figma "after delay") |
|---|---|---|
| Idle | the box is empty, or you are typing | blinks every 2.6 s |
| Working 1 and 2 | Kubo is waiting on the AI; Send becomes Stop | types on a tiny laptop, frames swap every 180 ms |
| Listening | the mic is on | sound waves beside the head |
| Happy | a command worked | ^ ^ eyes and blush, back to Idle after 1.6 s |
| Sleepy 1 and 2 | two minutes alone | a Z rises and falls every 800 ms |

Kubo hops onto an open menu (the subject picker) and back. Only one Kubo moves
at a time; replies carry the still glyph. In code it is an SVG (about 50
rectangles a frame) or a CSS sprite stepped with `steps()`, with no WebGL. With
reduced motion it shows Idle without blinking.

![Phone home, dark](kubo/v2-phone.webp)

### Contrast (v2)

Measured with the WCAG 2 formula; the message box glass is blended over the page.

| Text | Dark | Light |
|---|---|---|
| main | 12.37 to 18.31:1 | 15.52 to 19.46:1 |
| secondary | 5.53 to 8.19:1 | 6.33 to 7.93:1 |
| muted | 4.89 to 6.33:1 | 5.01 to 6.28:1 |
| accent | 10.32 to 15.28:1 | 4.91 to 6.16:1 |
| card labels on the dark preview | 15.28:1 | 13.86:1 |
| ink on the mint Send button | 15.28:1 | 15.28:1 |

Two findings from the check: card labels on the dark preview needed their own
mint variable (`text/on-preview-accent`; the light-mode accent was 2.87:1
there), and muted text must never sit on a hover background (4.28:1 in dark).

### Prototype (v2)

On the Screens v2 · Robot page, press Present:

1. **Desktop (dark):** open "Subject or folder" and Kubo hops onto the menu; pick
   a subject to close it. Click the message box to send: the chat opens and
   Kubo starts typing. New chat goes back.
2. **Desktop (light):** the same in Kubo's shell colours.
3. **Phone:** the home screen.

Rows, pickers and buttons show their hover state, and the pixel Kubo animates
by itself.

## 3. The mascot files, as found

Both files were opened with a small script and rendered with three.js r170, so
everything below was checked, not taken from the README files.

| File | Size | Triangles | Animation | What is inside |
|---|---|---|---|---|
| `tv_robot_animated.glb` | 376 KB | 14,898 | one clip, `TV_Robot_120Frame_Loop`, 4.96 s: idle, a blink and a double blink, a small hop | Kubo with the plain face (two white eyes), a cactus, pebbles and a 24 m floor |
| `tv_robot_5_emotions.glb` | 394 KB | 14,274 | five clips of 2.46 s: `01_Happy`, `02_Sad`, `03_Cry`, `04_Sleepy`, `05_Working` | Kubo with five face groups, a laptop for Working, the same props |

- **Made by a script, not exported from Blender.** The files' generator fields
  are `TV_Robot_Blender_Builder` and `TV_Robot_5Emotions_Builder`. The Blender
  scripts build a similar robot, but the GLB files are what the app would load.
- **Simple to drive.** No textures, no UVs, no bones: every part is its own mesh,
  moved by named nodes (`Head_Pivot`, `Arm_L_Pivot`, `Body_Pivot`). Faces switch
  by scaling `Face_Happy`, `Face_Sad` and the others between 0 and 1 with step
  keys, which three.js plays as they are. Kubo faces +Z with Y up, is about 2.7
  units tall, and the head is about 60% of that.
- **Light enough for the laptop:** about 15k triangles each.

**Fix before the app uses them:**

1. The happy eyes and the sad mouth are inside-out. Drawn normally they show as
   faint dotted lines; drawn double-sided they are solid. Flip those triangles in
   the file (or set the eye material double-sided).
2. Remove the cactus, the pebbles and the 24 m floor plane.
3. The emotions file has no plain face; only the other file has it, with the
   blink. Merge both into one `kubo.glb` with a `Face_Neutral` group and all six
   clips.
4. The "Zzz" in Sleepy are small bubbles (`Zzz_Bubble`), not letters, and are
   hard to see. Add Z shapes, or draw them in the UI.
5. Compress the merged file (meshopt) and load it lazily.

![Top: the faces as shipped. Bottom: the same faces drawn double-sided](kubo/face-fix.webp)

## 4. Kubo's states

The face always tells the truth about what the app is doing. It changes only
when something happens. The pixel Kubo (section 2) and the 3D Kubo share these
states.

| State | When | 3D clip |
|---|---|---|
| Idle | the default; blinks every few seconds | idle loop |
| Listening | the mic is on; the head tilts and a mint ring pulses with the voice | idle loop and a ring |
| Thinking | waiting for Gemini or Groq, reading files, making a plan | `05_Working` |
| Speaking | reading a reply aloud; the mint ring stays on | idle loop and a ring |
| Happy | a greeting, or a command that worked; once, then Idle | `01_Happy` |
| Celebrate | big wins only (downloads sorted, the week's tasks done); once | `01_Happy`, the hop |
| Sad | Kubo couldn't do it; always with the real reason and what still works | `02_Sad` |
| Crying | a deadline passed; once, on the Dashboard card only | `03_Cry` |
| Sleepy | two minutes with no input, or quiet hours; any input wakes Kubo | `04_Sleepy` |

Typed messages go straight from Idle to Thinking. Happy and Sad return to Idle
after about two seconds. The state machine diagram and the full event table are
on the Interactions page in Figma.

![Kubo's states, as drawn on the Kubo page in Figma](kubo/mascot-sheet.webp)

## 5. v1 theme: pastel glass (kept for comparison)

v1 is a robot theme with more glass: a light canvas with soft mint, sky, lilac
and blush colour blobs, frosted panels and "screen cards". It uses the Theme
collection (52 primitives, 43 theme variables in Light and Dark, 18 layout
variables). Mint `#7CF9E1`, sky `#A0EAFF` and blush `#FFB3C4` are the exact
colours of the model's code bars, tears and blush.

| Variable | Light | Dark | For |
|---|---|---|---|
| `bg/canvas` | `#EEF1F5` | `#0B0D10` | the page, under soft colour blobs |
| `glass/fill` | white 60% | white 6% | glass panels |
| `glass/fill-strong` | white 82% | white 10% | chat panel, composer, busy backgrounds |
| `surface/screen` | `#16191C` | `#000000` | Kubo's screen cards |
| `border/bezel` | `#CBD1D7` | `#3A3F44` | the 6 px bezel around screen cards |
| `text/primary` | `#0B0D10` | `#EEF1F5` | text |
| `text/secondary` | `#5B6166` | `#A3A9AE` | quieter text |
| `text/accent` | `#0B6E5F` | `#7CF9E1` | small accent text |
| `action/primary` | `#0B0D10` | `#7CF9E1` | the main button (white text in light, ink in dark) |

Glass rules from v1 that still apply to v2's message box and menus: glass only
on chrome, at most one glass layer on another, about three blurred layers on
screen at once, and never animate blur. The laptop (i5-10210U, integrated
graphics) has to stay smooth.

The type ramp and spacing are shared by both versions:

| Style | Font |
|---|---|
| Display XL / L | Gabarito Bold 44/48 and 32/38 |
| Heading M / S | Gabarito SemiBold 22/28 and 17/22 |
| Body L / M / S | Figtree Regular 16/24, 14/21, 12/16 |
| Label M / S | Figtree SemiBold 14/18 and 12/16 |
| Readout M / S | JetBrains Mono Medium 13/16 and 11/14, capitals |

Radii: 12, 18, 24, 32, 40 and full. Spacing: 4, 8, 12, 16, 20, 24, 32, 40, 48
and 64 px. Every v1 text pair also passed AA; the lowest was the blush badge in
light mode at 4.81:1.

## 6. v1 components

| Component | Variants and properties | For |
|---|---|---|
| Icon (18) | eleven icons from `frontend/src/components/icons.tsx` (all but SpeakerOff), plus Send, Plus, Search, ChevronDown, Wave, PanelLeft and Check | both versions |
| Kubo/Glyph | flat vector head | 16-28 px: favicon, logo, replies |
| Kubo/Avatar | State: Idle, Listening, Thinking, Speaking, Happy, Sad, Crying, Sleepy | 3D-render avatar, 28 px and up |
| Button | Style: Primary, Glass, Ghost; State: Default, Hover; Label, Show icon, Icon | actions |
| Badge | Tone: Mint, Sky, Amber, Coral, Blush, Lilac, Neutral; Label | statuses |
| Mic button, Nav item | Idle / Listening / Disabled; Default / Hover / Active | voice, the rail |
| Chat bubble | From: Kubo, You; Size: Default (340 px), Compact (240 px); Message | chat |
| Composer, Kubo says | Idle / Listening; Mood: Happy, Thinking, Sad | the message box, Kubo's screen card |
| Task row, Stat tile, Kubo dock | Todo / Suggested / Done / Overdue; four tones; Default / Hover / Listening | lists and numbers |

v2 adds Kubo/Pixel, Side item, Picker, Icon button, Send button, Menu item,
Action chip, Message box, Recent card and Message (section 2).

## 7. v1 screens

Nine frames on the Screens v1 · Glass page: Desktop Dashboard (light, dark and
with the Kubo panel open), Desktop Chat (light and dark), and Phone Dashboard
(light and dark), voice mode and Kubo's answer. On phones, Kubo is the raised
button in the middle of the tab bar; v2 uses a sidebar drawer instead
(section 12).

![v1: desktop dashboard, light](kubo/dashboard-light.webp)

![v1: desktop chat, dark](kubo/chat-dark.webp)

![v1: phone dashboard, voice mode, Kubo's answer](kubo/phone.webp)

## 8. Interactions and motion

The v1 Screens page has three prototype flows of its own: on desktop, Kubo at
the bottom right slides a chat panel in (Smart Animate, 400 ms); on the phone,
the Kubo tab opens voice mode, and Send to Kubo shows the answer. Components react
wherever they are used. On hover, Primary buttons glow mint, Glass buttons get
a mint edge, and Ghost buttons and nav items get a soft fill. The mic toggles
listening, and the mic inside a composer switches the whole composer to
Listening. Hovering the dock or an avatar makes Kubo smile.

Motion rules (both versions):

- Hover 150 ms ease-out. Panels 400 ms. The phone sheet moves up in 350 ms.
- Faces switch instantly; bodies ease. Animate opacity and transform only.
- Reduced motion: no hops or head bobs, faces crossfade in 120 ms, rings stay still.
- Never move Kubo while you are typing or reading.

## 9. Kubo in 3D, inside the app

- In v2 the everyday Kubo is the pixel one. The 3D Kubo is for big moments: the
  first run, celebrations and voice mode.
- three.js and its GLTFLoader, in a chunk that loads only where the 3D Kubo
  appears, so there is never more than one 3D canvas on screen.
- Render only while Kubo is visible, cap the pixel ratio at 1.5, and pause in
  background tabs. With reduced motion, show the still images instead.
- The PNG renders double as avatars and as what shows while the model loads.
- The state machine listens to events the app already has: mic on and off,
  request sent, reply ready, the action's result, and idle time.

## 10. How the design maps to the code

| Design | Code |
|---|---|
| Robot variables (v2) | Tailwind tokens in `frontend/src/index.css`: the `stone` scale is Kubo's greys (`bg/app` is `stone-100`, or `stone-950` in dark mode; `surface/card` is `stone-50` or `stone-900`; `surface/raised` is `stone-800` in dark), plus `screen`, `sidebar`, `glow`, `glow-soft` and `accent`. Dark mode follows the system through `prefers-color-scheme` |
| Pixel Kubo colours | `--kubo-shell`, `-shade`, `-screen`, `-eye`, `-glow`, `-blush`, `-laptop` in `index.css` |
| Sidebar, Home, Chat (v2) | `components/Sidebar.tsx`, `components/Layout.tsx` (sidebar, phone drawer, corner Kubo), `pages/Home.tsx`, `pages/Chat.tsx`, and `components/MessageBox.tsx` |
| Pixel Kubo, glyph and "Kubo says" | `PixelKubo`, `KuboGlyph` and `KuboCard` in `components/Kubo.tsx`; the frames in `lib/pixelKubo.ts`; the loops in `index.css` |
| Buttons, cards, badges | `components/ui.tsx` (`Card` tones card, screen, glow, shell; `Readout` for screen labels) |
| Icons | `components/icons.tsx`, with Plus, Send, Panel, Close, Check and Chevron added |
| Kubo's name in replies | `NAME` in `backend/src/contextos/agent/kubo.py` |
| Voice | `frontend/src/lib/voice.ts` (it still prefers an Indian-English female voice; section 12) |

## 11. Build plan

1. **Rename Khushi to Kubo** (done). Saved chat rows with `role = "khushi"` are
   relabelled at startup (`db._rename_assistant`), "hey Khushi" still works,
   and "Kubo for Chrome" kept the extension's ID (it comes from the key in
   `manifest.json`).
2. **Robot tokens, fonts and effects** (done) in `index.css`, with JetBrains
   Mono added. The cream theme was replaced, not kept as a second theme; it is
   in git history.
3. **Pixel Kubo** (done): the eight frames as SVG rectangles, two frames per
   loop swapped by CSS, driven by the chat's state (section 4).
4. **Layout and screens** (done): the sidebar, the chat-first Home with the
   message box and the recent cards, the chat page, the phone drawer, and Kubo
   in the corner of the other pages. Not built yet from the design: Search in
   the sidebar, the "Subject or folder" picker (and Kubo hopping onto it), Send
   turning into Stop while Kubo works, and recent cards that scroll sideways on
   phones (they stack instead).
5. **Fix and merge the 3D model** into `kubo.glb` (section 3), and export the PNG
   stills from that same file.
6. **The 3D Kubo** for big moments.
7. **Check** (done for v2 on 30 November 2026): every page in light and dark at
   375 px, about 460 px and 1440 px with no sideways scrolling, and 70 colour
   pairs at AA (DESIGN.md). Reduced motion stops the loops in CSS but was not
   tried in a browser, and the frame rate waits for the 3D Kubo.

## 12. Still open

- **Kubo's voice and pronouns.** Khushi was "she", with a female Indian-English
  voice. Kubo kept that voice for now and is "Kubo" or "it" in the text. Keep
  the voice, or give Kubo a new one?

Settled by building v2 as designed, and easy to change:

- **Mode:** follows the system's light or dark setting.
- **First screen:** the chat-first Home; the Dashboard is a page in the sidebar.
- **Phone:** a sidebar drawer like the Claude app.
- **Cream theme:** replaced by v2.

## 13. How this was made

The renders come from a small three.js page that posed each clip, drew it with
soft studio light and saved transparent PNGs. The pixel Kubo was drawn from
those renders, one row of pixels at a time. The Figma file was built through
Figma's MCP server: variables and styles first, then components from them, then
screens made only of component instances, then the prototype links. In
Figma's plugin API, prototype transition durations are in seconds and
"after delay" timeouts in milliseconds. Figma's docs cap View and Collab seats
at 20 MCP read calls a month; this account's seat is View, so most checks were
done from the writing side. A Full seat lifts that limit.
