//! The talk key, as a pure state machine (F2.2). The keyboard hook (win.rs) feeds
//! it every key and mouse event and does what it says: swallow the event or let
//! it through, replay a held-back key after all, and tell the server how the
//! hold is going. No Windows here, so all of it is tested on any system.
//!
//! The student's choice (17 Dec 2026): hold Space for 2 seconds.
//! - Space goes down: it is held back (the app doesn't see it yet).
//! - Let go before 2 s: the space is typed after all, on release.
//! - Another key, a click or the wheel while it is held back: the press was
//!   typing, a shortcut or Figma's hold-Space-to-pan, so the space goes to the
//!   app first and then that key or click, in that order.
//! - Held 2 s: Kubo listens until it comes up. Along the way the server hears
//!   "arming" (the orb shows the hold filling up) and "prepare" (the mic opens
//!   early, so it is ready when the hold is reached).
//! - Space with Ctrl, Alt, Shift or Win already held, injected keys (our own
//!   replays, on-screen keyboards), a paused Kubo and full-screen apps: untouched.
//! - Modifier talk keys (Right Ctrl...) are only watched, never held back: using
//!   one in a shortcut cancels the turn.
//! - While a turn is live a short hold (300 ms) is enough to interrupt Kubo, and
//!   Esc stops it.

// Only Windows' hook runs the whole machine. Elsewhere the desktop's own shortcut
// stands in for it (other.rs), and only the tests use the rest.
#![cfg_attr(not(windows), allow(dead_code))]

/// Windows virtual-key codes (the same numbers on every system here).
pub mod vk {
    pub const SPACE: u32 = 0x20;
    pub const ESCAPE: u32 = 0x1B;
    pub const CAPITAL: u32 = 0x14;
    pub const SCROLL: u32 = 0x91;
    pub const PAUSE: u32 = 0x13;
    pub const INSERT: u32 = 0x2D;
    pub const RSHIFT: u32 = 0xA1;
    pub const RCONTROL: u32 = 0xA3;
    pub const RMENU: u32 = 0xA5;
    pub const F1: u32 = 0x70;
}

/// The key the server names (talk/prefs.py KEYS), as a virtual-key code.
pub fn key_code(name: &str) -> Option<u32> {
    Some(match name {
        "Space" => vk::SPACE,
        "RightCtrl" => vk::RCONTROL,
        "RightAlt" => vk::RMENU,
        "RightShift" => vk::RSHIFT,
        "CapsLock" => vk::CAPITAL,
        "ScrollLock" => vk::SCROLL,
        "Pause" => vk::PAUSE,
        "Insert" => vk::INSERT,
        _ => {
            let n: u32 = name.strip_prefix('F')?.parse().ok()?;
            if !(1..=24).contains(&n) {
                return None;
            }
            vk::F1 + n - 1
        }
    })
}

#[derive(Clone, Debug, PartialEq)]
pub struct Config {
    pub key: u32,
    /// Hold this long for Kubo to listen.
    pub hold_ms: u64,
    /// ... or this long while a turn is live (to interrupt Kubo).
    pub live_hold_ms: u64,
    /// Show the orb's filling ring after this long.
    pub show_ms: u64,
    /// Open the mic after this long, so it is ready when the hold is reached.
    pub prepare_ms: u64,
    /// Only watch the key, never hold it back (Right Ctrl and the like).
    pub modifier: bool,
}

impl Default for Config {
    fn default() -> Self {
        Config { key: vk::SPACE, hold_ms: 2000, live_hold_ms: 300, show_ms: 500, prepare_ms: 1700, modifier: false }
    }
}

/// One keyboard event as the hook saw it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct KeyEvent {
    pub vk: u32,
    pub scan: u32,
    pub extended: bool,
    pub up: bool,
}

/// One mouse event the hook saw (moves are never passed to the machine).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct MouseEvent {
    /// WM_LBUTTONDOWN, WM_MOUSEWHEEL... as the hook got it.
    pub message: u32,
    pub x: i32,
    pub y: i32,
    pub data: u32,
    /// A button going down or the wheel turning: an action, not a release.
    pub press: bool,
}

/// What the server hears (the shell's WebSocket, `key` phases and `esc`).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Emit {
    Arming,
    Prepare,
    Start,
    End,
    Cancel,
    Esc,
}

/// Events to send into the system after all, in this order.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Replay {
    Key(KeyEvent),
    Mouse(MouseEvent),
}

#[derive(Debug, Default, PartialEq)]
pub struct Out {
    /// Keep this event from the app.
    pub swallow: bool,
    pub replay: Vec<Replay>,
    pub emit: Vec<Emit>,
}

impl Out {
    fn pass() -> Self {
        Out::default()
    }
    fn swallow() -> Self {
        Out { swallow: true, ..Out::default() }
    }
}

/// What the hook knows about the moment the talk key went down.
#[derive(Clone, Copy, Debug, Default)]
pub struct Context {
    /// Ctrl, Alt, Shift or Win is already held: a shortcut, not a hold.
    pub modifiers_held: bool,
    /// Paused from the tray, or a full-screen app (a game, a slideshow) in front.
    pub blocked: bool,
}

#[derive(Clone, Copy, Debug, PartialEq)]
enum State {
    Idle,
    /// The key is down and held back; not held long enough yet.
    Pending {
        since: u64,
        down: KeyEvent,
        armed: bool,
        prepared: bool,
    },
    /// Held long enough: Kubo listens until the key comes up.
    Talking,
    /// The press stopped being a talk (Esc, or another key while talking): the
    /// key's repeats and release are still kept from the app, whose never saw it go down.
    Spent,
    /// The press belongs to the app (typing, a shortcut): its repeats and release pass.
    Passing,
    /// A modifier talk key is down (only watched).
    Watching {
        since: u64,
        armed: bool,
        prepared: bool,
        started: bool,
        spoiled: bool,
    },
}

pub struct Machine {
    config: Config,
    /// The config of the press in progress (a change mid-press waits for the next).
    press: Config,
    state: State,
    /// A turn is listening, thinking or speaking (the server says).
    live: bool,
    /// Esc went down while live and was kept: keep its release too.
    esc_held: bool,
}

impl Machine {
    pub fn new(config: Config) -> Self {
        Machine { press: config.clone(), config, state: State::Idle, live: false, esc_held: false }
    }

    pub fn set_config(&mut self, config: Config) {
        self.config = config;
    }

    pub fn config(&self) -> &Config {
        &self.config
    }

    pub fn set_live(&mut self, live: bool) {
        self.live = live;
    }

    /// Forget any press in progress (after sleep, or when the hook is put back).
    pub fn reset(&mut self) {
        self.state = State::Idle;
        self.esc_held = false;
    }

    /// The talk key is down and the machine is waiting on it: watch the mouse too.
    pub fn wants_mouse(&self) -> bool {
        matches!(self.state, State::Pending { .. } | State::Watching { started: false, spoiled: false, .. })
    }

    /// When `tick` should next be called (ms, same clock as `now`), if at all.
    pub fn next_deadline(&self) -> Option<u64> {
        let p = &self.press;
        let threshold = self.threshold();
        match self.state {
            State::Pending { since, armed, prepared, .. }
            | State::Watching { since, armed, prepared, started: false, spoiled: false } => {
                let mut next = since + threshold;
                if !armed && !self.live {
                    next = next.min(since + p.show_ms);
                }
                if !prepared {
                    next = next.min(since + p.prepare_ms.min(threshold));
                }
                Some(next)
            }
            _ => None,
        }
    }

    /// How long this press must be held. While Kubo is busy a short hold is enough
    /// (never longer than the usual one: a key with no hold interrupts at once).
    fn threshold(&self) -> u64 {
        if self.live {
            self.press.live_hold_ms.min(self.press.hold_ms)
        } else {
            self.press.hold_ms
        }
    }

    /// Time passed: emit what the hold has reached.
    pub fn tick(&mut self, now: u64) -> Out {
        let mut out = Out::pass();
        self.advance(now, &mut out);
        out
    }

    fn advance(&mut self, now: u64, out: &mut Out) {
        let threshold = self.threshold();
        let (show, prepare) = (self.press.show_ms, self.press.prepare_ms.min(threshold));
        let live = self.live;
        match &mut self.state {
            State::Pending { since, armed, prepared, .. } => {
                let held = now.saturating_sub(*since);
                if !*armed && !live && held >= show {
                    *armed = true;
                    out.emit.push(Emit::Arming);
                }
                if !*prepared && held >= prepare {
                    *prepared = true;
                    out.emit.push(Emit::Prepare);
                }
                if held >= threshold {
                    if !*armed && !live {
                        out.emit.push(Emit::Arming);
                    }
                    out.emit.push(Emit::Start);
                    self.state = State::Talking;
                }
            }
            State::Watching { since, armed, prepared, started, spoiled } if !*started && !*spoiled => {
                let held = now.saturating_sub(*since);
                if !*armed && !live && held >= show {
                    *armed = true;
                    out.emit.push(Emit::Arming);
                }
                if !*prepared && held >= prepare {
                    *prepared = true;
                    out.emit.push(Emit::Prepare);
                }
                if held >= threshold {
                    if !*armed && !live {
                        *armed = true;
                        out.emit.push(Emit::Arming);
                    }
                    *started = true;
                    out.emit.push(Emit::Start);
                }
            }
            _ => {}
        }
    }

    /// A key went down or up. `injected`: sent by a program (our own replays among them).
    pub fn key(&mut self, e: KeyEvent, injected: bool, cx: Context, now: u64) -> Out {
        if injected {
            return Out::pass();
        }
        // A press in progress keeps the key it started with; a new one uses the new key.
        let talk_key = match self.state {
            State::Idle => e.vk == self.config.key,
            _ => e.vk == self.press.key,
        };
        match self.state {
            State::Idle => {
                if e.vk == vk::ESCAPE {
                    return self.escape(e);
                }
                if !talk_key || e.up {
                    return Out::pass();
                }
                self.press = self.config.clone();
                if cx.blocked {
                    // Untouched: the app gets the key as if Kubo weren't there.
                    self.state = if self.press.modifier { State::Idle } else { State::Passing };
                    return Out::pass();
                }
                if cx.modifiers_held {
                    self.state = if self.press.modifier { State::Idle } else { State::Passing };
                    return Out::pass();
                }
                let mut out = if self.press.modifier {
                    self.state =
                        State::Watching { since: now, armed: false, prepared: false, started: false, spoiled: false };
                    Out::pass()
                } else {
                    self.state = State::Pending { since: now, down: e, armed: false, prepared: false };
                    Out::swallow()
                };
                self.advance(now, &mut out);
                out
            }
            State::Pending { down, armed, .. } => {
                if talk_key {
                    if !e.up {
                        return Out::swallow(); // auto-repeat
                    }
                    // Let go early: it was a space after all, typed now.
                    self.state = State::Idle;
                    let mut out = Out::swallow();
                    out.replay = vec![Replay::Key(down), Replay::Key(e)];
                    if armed {
                        out.emit.push(Emit::Cancel);
                    }
                    return out;
                }
                if e.up {
                    // A key let go from before (fast typing): nothing to do with the hold.
                    return Out::pass();
                }
                // Another key: typing or a shortcut. The space first, then this key.
                self.state = State::Passing;
                let mut out = Out::swallow();
                out.replay = vec![Replay::Key(down), Replay::Key(e)];
                if armed {
                    out.emit.push(Emit::Cancel);
                }
                out
            }
            State::Talking => {
                if talk_key {
                    if !e.up {
                        return Out::swallow();
                    }
                    self.state = State::Idle;
                    let mut out = Out::swallow();
                    out.emit.push(Emit::End);
                    return out;
                }
                if e.up {
                    return Out::pass();
                }
                if e.vk == vk::ESCAPE {
                    self.state = State::Spent;
                    self.esc_held = true;
                    let mut out = Out::swallow();
                    out.emit.push(Emit::Esc);
                    return out;
                }
                // Typing while holding the talk key: it goes to the app, and Kubo
                // drops the turn if nothing was said yet.
                self.state = State::Spent;
                let mut out = Out::pass();
                out.emit.push(Emit::Cancel);
                out
            }
            State::Spent => {
                if talk_key {
                    if e.up {
                        self.state = State::Idle;
                        let mut out = Out::swallow();
                        out.emit.push(Emit::End);
                        return out;
                    }
                    return Out::swallow();
                }
                if e.vk == vk::ESCAPE && e.up && self.esc_held {
                    self.esc_held = false;
                    return Out::swallow();
                }
                Out::pass()
            }
            State::Passing => {
                if talk_key && e.up {
                    self.state = State::Idle;
                }
                Out::pass()
            }
            State::Watching { armed, started, spoiled, .. } => {
                if talk_key {
                    if !e.up {
                        return Out::pass(); // auto-repeat
                    }
                    self.state = State::Idle;
                    let mut out = Out::pass();
                    if started && !spoiled {
                        out.emit.push(Emit::End);
                    } else if armed && !spoiled {
                        out.emit.push(Emit::Cancel);
                    }
                    return out;
                }
                if e.up || spoiled {
                    return Out::pass();
                }
                if e.vk == vk::ESCAPE && started {
                    self.spoil();
                    self.esc_held = true;
                    let mut out = Out::swallow();
                    out.emit.push(Emit::Esc);
                    return out;
                }
                // Right Ctrl + C: a shortcut, not a word for Kubo.
                self.spoil();
                let mut out = Out::pass();
                if armed || started {
                    out.emit.push(Emit::Cancel);
                }
                out
            }
        }
    }

    fn spoil(&mut self) {
        if let State::Watching { spoiled, .. } = &mut self.state {
            *spoiled = true;
        }
    }

    /// Esc with nothing held: it stops Kubo while a turn is live, else it's the app's.
    fn escape(&mut self, e: KeyEvent) -> Out {
        if e.up {
            if self.esc_held {
                self.esc_held = false;
                return Out::swallow();
            }
            return Out::pass();
        }
        if self.live || self.esc_held {
            if !self.esc_held {
                self.esc_held = true;
                let mut out = Out::swallow();
                out.emit.push(Emit::Esc);
                return out;
            }
            return Out::swallow(); // auto-repeat
        }
        Out::pass()
    }

    /// A mouse button or the wheel. Moves never come here.
    pub fn mouse(&mut self, m: MouseEvent, injected: bool) -> Out {
        if injected || !m.press {
            return Out::pass();
        }
        match self.state {
            State::Pending { down, armed, .. } => {
                // Space + click (Figma's pan, a drag): the space first, then the click.
                self.state = State::Passing;
                let mut out = Out::swallow();
                out.replay = vec![Replay::Key(down), Replay::Mouse(m)];
                if armed {
                    out.emit.push(Emit::Cancel);
                }
                out
            }
            State::Watching { armed, started, spoiled: false, .. } if !started => {
                // Ctrl + click: a shortcut.
                self.spoil();
                let mut out = Out::pass();
                if armed {
                    out.emit.push(Emit::Cancel);
                }
                out
            }
            _ => Out::pass(),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const SPACE: KeyEvent = KeyEvent { vk: vk::SPACE, scan: 0x39, extended: false, up: false };
    const SPACE_UP: KeyEvent = KeyEvent { vk: vk::SPACE, scan: 0x39, extended: false, up: true };
    const A: KeyEvent = KeyEvent { vk: 0x41, scan: 0x1E, extended: false, up: false };
    const A_UP: KeyEvent = KeyEvent { vk: 0x41, scan: 0x1E, extended: false, up: true };
    const ESC: KeyEvent = KeyEvent { vk: vk::ESCAPE, scan: 0x01, extended: false, up: false };
    const ESC_UP: KeyEvent = KeyEvent { vk: vk::ESCAPE, scan: 0x01, extended: false, up: true };
    const RCTRL: KeyEvent = KeyEvent { vk: vk::RCONTROL, scan: 0x1D, extended: true, up: false };
    const RCTRL_UP: KeyEvent = KeyEvent { vk: vk::RCONTROL, scan: 0x1D, extended: true, up: true };
    const CLICK: MouseEvent = MouseEvent { message: 0x0201, x: 10, y: 20, data: 0, press: true };
    const FREE: Context = Context { modifiers_held: false, blocked: false };

    fn space() -> Machine {
        Machine::new(Config::default())
    }

    /// Runs `tick` at every deadline up to `until`, collecting what it emits.
    fn run_until(m: &mut Machine, until: u64) -> Vec<Emit> {
        let mut emitted = vec![];
        while let Some(at) = m.next_deadline() {
            if at > until {
                break;
            }
            emitted.extend(m.tick(at).emit);
        }
        emitted
    }

    #[test]
    fn names_the_keys_the_server_offers() {
        assert_eq!(key_code("Space"), Some(vk::SPACE));
        assert_eq!(key_code("RightCtrl"), Some(vk::RCONTROL));
        assert_eq!(key_code("F1"), Some(0x70));
        assert_eq!(key_code("F24"), Some(0x87));
        assert_eq!(key_code("F25"), None);
        assert_eq!(key_code("Enter"), None);
    }

    #[test]
    fn a_quick_tap_types_a_space_on_release() {
        let mut m = space();
        let down = m.key(SPACE, false, FREE, 0);
        assert!(down.swallow && down.replay.is_empty() && down.emit.is_empty());
        assert_eq!(m.key(SPACE, false, FREE, 30), Out::swallow()); // auto-repeat
        let up = m.key(SPACE_UP, false, FREE, 90);
        assert!(up.swallow);
        assert_eq!(up.replay, vec![Replay::Key(SPACE), Replay::Key(SPACE_UP)]);
        assert!(up.emit.is_empty(), "the orb never showed, so nothing to cancel");
        // Our own replays pass untouched.
        assert_eq!(m.key(SPACE, true, FREE, 91), Out::pass());
        assert_eq!(m.key(SPACE_UP, true, FREE, 91), Out::pass());
    }

    #[test]
    fn holding_two_seconds_arms_prepares_and_starts_then_ends_on_release() {
        let mut m = space();
        m.key(SPACE, false, FREE, 1000);
        assert_eq!(m.next_deadline(), Some(1500));
        assert_eq!(run_until(&mut m, 1499), vec![]);
        assert_eq!(run_until(&mut m, 1500), vec![Emit::Arming]);
        assert_eq!(m.next_deadline(), Some(2700));
        assert_eq!(run_until(&mut m, 2700), vec![Emit::Prepare]);
        assert_eq!(run_until(&mut m, 3000), vec![Emit::Start]);
        assert_eq!(m.next_deadline(), None);
        assert!(!m.wants_mouse());
        let up = m.key(SPACE_UP, false, FREE, 5000);
        assert!(up.swallow && up.replay.is_empty());
        assert_eq!(up.emit, vec![Emit::End]);
    }

    #[test]
    fn letting_go_after_the_ring_showed_cancels_and_still_types_the_space() {
        let mut m = space();
        m.key(SPACE, false, FREE, 0);
        run_until(&mut m, 800);
        let up = m.key(SPACE_UP, false, FREE, 800);
        assert_eq!(up.emit, vec![Emit::Cancel]);
        assert_eq!(up.replay, vec![Replay::Key(SPACE), Replay::Key(SPACE_UP)]);
    }

    #[test]
    fn typing_fast_keeps_the_letters_in_order() {
        // "a b": a down, space down, a up, b down, space up, b up.
        let mut m = space();
        assert_eq!(m.key(A, false, FREE, 0), Out::pass());
        assert!(m.key(SPACE, false, FREE, 40).swallow);
        assert_eq!(m.key(A_UP, false, FREE, 60), Out::pass());
        let b = KeyEvent { vk: 0x42, scan: 0x30, extended: false, up: false };
        let out = m.key(b, false, FREE, 90);
        assert!(out.swallow);
        assert_eq!(out.replay, vec![Replay::Key(SPACE), Replay::Key(b)]);
        assert_eq!(m.key(SPACE_UP, false, FREE, 120), Out::pass());
        assert_eq!(m.next_deadline(), None);
    }

    #[test]
    fn space_with_a_click_goes_to_the_app_first_for_figmas_pan() {
        let mut m = space();
        m.key(SPACE, false, FREE, 0);
        assert!(m.wants_mouse());
        let out = m.mouse(CLICK, false);
        assert!(out.swallow);
        assert_eq!(out.replay, vec![Replay::Key(SPACE), Replay::Mouse(CLICK)]);
        assert!(!m.wants_mouse());
        // The rest of the press is the app's: repeats and release pass.
        assert_eq!(m.key(SPACE, false, FREE, 3000), Out::pass());
        assert_eq!(m.key(SPACE_UP, false, FREE, 3100), Out::pass());
        assert_eq!(m.next_deadline(), None);
    }

    #[test]
    fn a_shortcut_or_a_paused_kubo_leaves_space_alone() {
        let mut m = space();
        let held = Context { modifiers_held: true, blocked: false };
        assert_eq!(m.key(SPACE, false, held, 0), Out::pass());
        assert_eq!(m.next_deadline(), None);
        assert_eq!(m.key(SPACE_UP, false, held, 3000), Out::pass());

        let blocked = Context { modifiers_held: false, blocked: true };
        assert_eq!(m.key(SPACE, false, blocked, 0), Out::pass());
        assert_eq!(run_until(&mut m, 5000), vec![]);
        assert_eq!(m.key(SPACE_UP, false, blocked, 5000), Out::pass());
    }

    #[test]
    fn while_kubo_is_live_a_short_hold_interrupts_and_esc_stops_it() {
        let mut m = space();
        m.set_live(true);
        m.key(SPACE, false, FREE, 0);
        // No ring while live (the orb shows already), and the mic opens with the
        // start: typing while Kubo talks never opens it.
        assert_eq!(run_until(&mut m, 299), vec![]);
        assert_eq!(run_until(&mut m, 300), vec![Emit::Prepare, Emit::Start]);
        assert_eq!(m.key(SPACE_UP, false, FREE, 900).emit, vec![Emit::End]);

        let esc = m.key(ESC, false, FREE, 1000);
        assert!(esc.swallow);
        assert_eq!(esc.emit, vec![Emit::Esc]);
        assert_eq!(m.key(ESC, false, FREE, 1030), Out::swallow()); // auto-repeat
        m.set_live(false); // Kubo stopped
        assert_eq!(m.key(ESC_UP, false, FREE, 1100), Out::swallow());
        assert_eq!(m.key(ESC, false, FREE, 2000), Out::pass());
        assert_eq!(m.key(ESC_UP, false, FREE, 2050), Out::pass());
    }

    #[test]
    fn esc_or_typing_while_talking_and_the_key_still_comes_up_quietly() {
        let mut m = space();
        m.key(SPACE, false, FREE, 0);
        run_until(&mut m, 2000);
        let esc = m.key(ESC, false, FREE, 2500);
        assert!(esc.swallow);
        assert_eq!(esc.emit, vec![Emit::Esc]);
        assert_eq!(m.key(ESC_UP, false, FREE, 2550), Out::swallow());
        let up = m.key(SPACE_UP, false, FREE, 2600);
        assert!(up.swallow && up.replay.is_empty(), "the app never saw the space go down");

        m.key(SPACE, false, FREE, 3000);
        run_until(&mut m, 5000);
        let typed = m.key(A, false, FREE, 5100);
        assert!(!typed.swallow);
        assert_eq!(typed.emit, vec![Emit::Cancel]);
        assert!(m.key(SPACE, false, FREE, 5130).swallow);
        assert_eq!(m.key(SPACE_UP, false, FREE, 5200).emit, vec![Emit::End]);
    }

    #[test]
    fn a_key_with_no_hold_interrupts_kubo_at_once() {
        let config = Config { key: vk::F1 + 7, hold_ms: 0, show_ms: 0, prepare_ms: 0, ..Config::default() };
        let mut m = Machine::new(config);
        m.set_live(true);
        let f8 = KeyEvent { vk: vk::F1 + 7, scan: 0x42, extended: false, up: false };
        let down = m.key(f8, false, FREE, 0);
        assert!(down.swallow);
        assert_eq!(down.emit, vec![Emit::Prepare, Emit::Start]);
    }

    #[test]
    fn a_modifier_talk_key_is_only_watched() {
        let config =
            Config { key: vk::RCONTROL, hold_ms: 0, show_ms: 0, prepare_ms: 0, modifier: true, ..Config::default() };
        let mut m = Machine::new(config);
        let down = m.key(RCTRL, false, FREE, 0);
        assert!(!down.swallow);
        assert_eq!(down.emit, vec![Emit::Arming, Emit::Prepare, Emit::Start]);
        let up = m.key(RCTRL_UP, false, FREE, 2000);
        assert!(!up.swallow);
        assert_eq!(up.emit, vec![Emit::End]);

        // Right Ctrl + C: a shortcut. The turn is cancelled and C reaches the app.
        m.key(RCTRL, false, FREE, 3000);
        let c = KeyEvent { vk: 0x43, scan: 0x2E, extended: false, up: false };
        let out = m.key(c, false, FREE, 3050);
        assert!(!out.swallow);
        assert_eq!(out.emit, vec![Emit::Cancel]);
        assert_eq!(m.key(RCTRL_UP, false, FREE, 3100).emit, vec![]);
    }

    #[test]
    fn a_held_modifier_key_waits_for_its_hold_and_a_click_spoils_it() {
        let config = Config {
            key: vk::RCONTROL,
            hold_ms: 600,
            show_ms: 150,
            prepare_ms: 300,
            modifier: true,
            ..Config::default()
        };
        let mut m = Machine::new(config);
        m.key(RCTRL, false, FREE, 0);
        assert!(m.wants_mouse());
        assert_eq!(run_until(&mut m, 200), vec![Emit::Arming]);
        let click = m.mouse(CLICK, false);
        assert!(!click.swallow);
        assert_eq!(click.emit, vec![Emit::Cancel]);
        assert_eq!(run_until(&mut m, 2000), vec![]);
        assert_eq!(m.key(RCTRL_UP, false, FREE, 2000).emit, vec![]);
    }

    #[test]
    fn a_new_key_applies_from_the_next_press() {
        let mut m = space();
        m.key(SPACE, false, FREE, 0);
        m.set_config(Config { key: vk::CAPITAL, ..Config::default() });
        // The press in progress keeps Space.
        let up = m.key(SPACE_UP, false, FREE, 100);
        assert_eq!(up.replay.len(), 2);
        assert_eq!(m.key(SPACE, false, FREE, 200), Out::pass());
        let caps = KeyEvent { vk: vk::CAPITAL, scan: 0x3A, extended: false, up: false };
        assert!(m.key(caps, false, FREE, 300).swallow);
    }

    #[test]
    fn reset_forgets_a_press_across_sleep() {
        let mut m = space();
        m.key(SPACE, false, FREE, 0);
        m.reset();
        assert_eq!(m.next_deadline(), None);
        assert_eq!(m.key(SPACE_UP, false, FREE, 10), Out::pass());
    }
}
