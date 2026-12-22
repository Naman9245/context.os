//! Windows: the talk key (low-level keyboard and mouse hooks around keys.rs), sleep
//! and lock, full-screen apps, the quick-type key; and the Win32 Kubo's windows
//! need: the orb shown without taking the focus, the mic for Kubo's own pages.
//!
//! The hooks live on one thread of their own with a message loop: Windows calls
//! them there for every key and click, so they must answer at once. They run the
//! state machine, put what it says to the server on a channel, and send the held
//! back keys with SendInput, which also runs on that thread, so the order holds.

use std::cell::RefCell;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc;
use std::thread::JoinHandle;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use windows::core::{w, HSTRING, PWSTR};
use windows::Win32::Foundation::{HANDLE, HWND, LPARAM, LRESULT, WAIT_TIMEOUT, WPARAM};
use windows::Win32::System::LibraryLoader::GetModuleHandleW;
use windows::Win32::System::Power::RegisterSuspendResumeNotification;
use windows::Win32::System::RemoteDesktop::{WTSRegisterSessionNotification, NOTIFY_FOR_THIS_SESSION};
use windows::Win32::System::Threading::{GetCurrentThreadId, INFINITE};
use windows::Win32::UI::Input::KeyboardAndMouse::{
    GetAsyncKeyState, RegisterHotKey, SendInput, UnregisterHotKey, HOT_KEY_MODIFIERS, INPUT, INPUT_0, INPUT_KEYBOARD,
    INPUT_MOUSE, KEYBDINPUT, KEYBD_EVENT_FLAGS, KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, MOD_ALT, MOD_CONTROL,
    MOD_NOREPEAT, MOD_SHIFT, MOD_WIN, MOUSEEVENTF_HWHEEL, MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_MIDDLEDOWN,
    MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_WHEEL, MOUSEEVENTF_XDOWN, MOUSEINPUT, VIRTUAL_KEY, VK_LCONTROL, VK_LMENU,
    VK_LSHIFT, VK_LWIN, VK_RCONTROL, VK_RMENU, VK_RSHIFT, VK_RWIN,
};
use windows::Win32::UI::Shell::{
    SHQueryUserNotificationState, ShellExecuteW, QUNS_BUSY, QUNS_PRESENTATION_MODE, QUNS_RUNNING_D3D_FULL_SCREEN,
};
use windows::Win32::UI::WindowsAndMessaging::{
    CallNextHookEx, CreateWindowExW, DefWindowProcW, DispatchMessageW, MsgWaitForMultipleObjectsEx, PeekMessageW,
    PostThreadMessageW, RegisterClassW, SetWindowPos, SetWindowsHookExW, ShowWindow, TranslateMessage,
    UnhookWindowsHookEx, DEVICE_NOTIFY_WINDOW_HANDLE, HC_ACTION, HHOOK, HWND_TOPMOST, KBDLLHOOKSTRUCT, LLKHF_EXTENDED,
    LLKHF_INJECTED, LLMHF_INJECTED, MSG, MSLLHOOKSTRUCT, MWMO_INPUTAVAILABLE, PBT_APMRESUMEAUTOMATIC,
    PBT_APMRESUMESUSPEND, PBT_APMSUSPEND, PM_NOREMOVE, PM_REMOVE, QS_ALLINPUT, SWP_NOACTIVATE, SWP_NOMOVE, SWP_NOSIZE,
    SW_HIDE, SW_SHOWNOACTIVATE, SW_SHOWNORMAL, WH_KEYBOARD_LL, WH_MOUSE_LL, WM_APP, WM_HOTKEY, WM_KEYUP,
    WM_LBUTTONDOWN, WM_MBUTTONDOWN, WM_MOUSEHWHEEL, WM_MOUSEMOVE, WM_MOUSEWHEEL, WM_POWERBROADCAST, WM_QUIT,
    WM_RBUTTONDOWN, WM_SYSKEYUP, WM_USER, WM_WTSSESSION_CHANGE, WM_XBUTTONDOWN, WNDCLASSW, WS_EX_TOOLWINDOW,
    WS_OVERLAPPED, WTS_SESSION_LOCK, WTS_SESSION_UNLOCK,
};

use crate::keys::{self, Context, Emit, KeyEvent, Machine, MouseEvent, Replay};
use crate::link::Combo;
use crate::orb::Rect;

/// Marks the input the shell sends (SendInput's dwExtraInfo), for anyone debugging.
const OURS: usize = 0x4B55_424F;
const WM_COMMAND_WAITING: u32 = WM_APP + 1;
const WM_MOUSE_HOOK: u32 = WM_APP + 2;
const QUICK_ID: i32 = 1;
const PROBE_ID: i32 = 2;

/// What the rest of the shell tells the key thread.
pub enum Command {
    Config(keys::Config),
    /// A turn is listening, thinking or speaking.
    Live(bool),
    /// Tray: Pause. Space goes to apps untouched while paused.
    Paused(bool),
    /// The line to the server is up; without it Space is left alone too.
    Connected(bool),
    /// The quick-type key to register, or none.
    Quick(Option<Combo>),
}

/// What the key thread tells the rest of the shell.
#[derive(Debug)]
pub enum Event {
    /// For the server, with the wall-clock time it happened at (ms).
    Key(Emit, f64),
    /// The laptop is going to sleep ("suspend") or woke up ("resume").
    Power(&'static str),
    /// The quick-type key was pressed.
    Quick,
    /// Another program registered the talk key / the quick-type key as its own shortcut.
    KeyTaken(bool),
    QuickTaken(bool),
}

/// The key thread. Dropping it unhooks everything.
pub struct Keys {
    thread: u32,
    commands: mpsc::Sender<Command>,
    join: Option<JoinHandle<()>>,
}

impl Keys {
    pub fn start(sink: impl Fn(Event) + Send + 'static) -> std::io::Result<Keys> {
        let (commands, inbox) = mpsc::channel();
        let (ready, started) = mpsc::channel();
        let join = std::thread::Builder::new().name("kubo-keys".into()).spawn(move || {
            // Give the thread its message queue before anyone posts to it.
            let mut msg = MSG::default();
            unsafe {
                let _ = PeekMessageW(&mut msg, None, WM_USER, WM_USER, PM_NOREMOVE);
            }
            let _ = ready.send(unsafe { GetCurrentThreadId() });
            run(inbox, Box::new(sink));
        })?;
        let thread = started.recv().map_err(std::io::Error::other)?;
        Ok(Keys { thread, commands, join: Some(join) })
    }

    pub fn send(&self, command: Command) {
        if self.commands.send(command).is_ok() {
            unsafe {
                let _ = PostThreadMessageW(self.thread, WM_COMMAND_WAITING, WPARAM(0), LPARAM(0));
            }
        }
    }
}

impl Drop for Keys {
    fn drop(&mut self) {
        unsafe {
            let _ = PostThreadMessageW(self.thread, WM_QUIT, WPARAM(0), LPARAM(0));
        }
        if let Some(join) = self.join.take() {
            let _ = join.join();
        }
    }
}

struct Hooks {
    machine: Machine,
    sink: Box<dyn Fn(Event)>,
    inbox: mpsc::Receiver<Command>,
    keyboard: Option<HHOOK>,
    mouse: Option<HHOOK>,
    paused: bool,
    connected: bool,
    asleep: bool,
    clock: Instant,
    mouse_asked: bool,
}

impl Hooks {
    fn now(&self) -> u64 {
        self.clock.elapsed().as_millis() as u64
    }

    fn emit(&self, emits: &[Emit]) {
        for &e in emits {
            (self.sink)(Event::Key(e, wall_ms()));
        }
    }

    /// New presses of the talk key go to apps untouched.
    fn blocked(&self, vk: u32) -> bool {
        self.paused || !self.connected || (vk == keys::vk::SPACE && FULL_SCREEN.load(Ordering::Relaxed))
    }
}

thread_local! {
    static HOOKS: RefCell<Option<Hooks>> = const { RefCell::new(None) };
}

/// A full-screen app is in front (a game, a video, a slideshow): Space is theirs.
/// Asked every 2 s on a thread of its own, so the hook never waits on the shell.
static FULL_SCREEN: AtomicBool = AtomicBool::new(false);

fn wall_ms() -> f64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs_f64() * 1000.0).unwrap_or(0.0)
}

fn with<T>(f: impl FnOnce(&mut Hooks) -> T) -> Option<T> {
    HOOKS.with(|cell| cell.try_borrow_mut().ok().and_then(|mut h| h.as_mut().map(f)))
}

fn run(inbox: mpsc::Receiver<Command>, sink: Box<dyn Fn(Event)>) {
    let _ = std::thread::Builder::new().name("kubo-fullscreen".into()).spawn(|| loop {
        FULL_SCREEN.store(full_screen_now(), Ordering::Relaxed);
        std::thread::sleep(Duration::from_secs(2));
    });
    HOOKS.with(|cell| {
        *cell.borrow_mut() = Some(Hooks {
            machine: Machine::new(keys::Config::default()),
            sink,
            inbox,
            keyboard: None,
            mouse: None,
            paused: false,
            connected: false,
            asleep: false,
            clock: Instant::now(),
            mouse_asked: false,
        })
    });
    install_keyboard();
    let _events = events_window();

    loop {
        let wait = with(|h| h.machine.next_deadline().map(|at| at.saturating_sub(h.now()))).flatten();
        let wait = wait.map_or(INFINITE, |ms| ms.min(u64::from(INFINITE - 1)) as u32);
        let woke = unsafe { MsgWaitForMultipleObjectsEx(None, wait, QS_ALLINPUT, MWMO_INPUTAVAILABLE) };
        if woke != WAIT_TIMEOUT {
            let mut msg = MSG::default();
            while unsafe { PeekMessageW(&mut msg, None, 0, 0, PM_REMOVE) }.as_bool() {
                match msg.message {
                    WM_QUIT => {
                        unhook_all();
                        return;
                    }
                    WM_COMMAND_WAITING => commands(),
                    WM_MOUSE_HOOK => sync_mouse_hook(),
                    WM_HOTKEY if msg.wParam.0 as i32 == QUICK_ID => {
                        with(|h| (h.sink)(Event::Quick));
                    }
                    _ => unsafe {
                        let _ = TranslateMessage(&msg);
                        DispatchMessageW(&msg);
                    },
                }
            }
        }
        let out = with(|h| {
            let now = h.now();
            let out = h.machine.tick(now);
            h.emit(&out.emit);
            out
        });
        if let Some(out) = out {
            replay(&out.replay);
        }
        sync_mouse_hook();
    }
}

fn commands() {
    while let Some(command) = with(|h| h.inbox.try_recv().ok()).flatten() {
        match command {
            Command::Config(config) => {
                let taken = !config.modifier && key_taken(config.key);
                with(|h| {
                    h.machine.set_config(config);
                    (h.sink)(Event::KeyTaken(taken));
                });
            }
            Command::Live(live) => {
                with(|h| h.machine.set_live(live));
            }
            Command::Paused(paused) => {
                with(|h| h.paused = paused);
            }
            Command::Connected(connected) => {
                with(|h| h.connected = connected);
            }
            Command::Quick(combo) => {
                unsafe {
                    let _ = UnregisterHotKey(None, QUICK_ID);
                }
                if let Some(combo) = combo {
                    let ok = unsafe { RegisterHotKey(None, QUICK_ID, modifiers(&combo), combo.key) }.is_ok();
                    with(|h| (h.sink)(Event::QuickTaken(!ok)));
                }
            }
        }
    }
}

fn modifiers(combo: &Combo) -> HOT_KEY_MODIFIERS {
    let mut m = MOD_NOREPEAT;
    if combo.ctrl {
        m |= MOD_CONTROL;
    }
    if combo.alt {
        m |= MOD_ALT;
    }
    if combo.shift {
        m |= MOD_SHIFT;
    }
    if combo.win {
        m |= MOD_WIN;
    }
    m
}

/// Another program has the key as its own shortcut (registered with Windows).
fn key_taken(vk: u32) -> bool {
    unsafe {
        if RegisterHotKey(None, PROBE_ID, MOD_NOREPEAT, vk).is_err() {
            return true;
        }
        let _ = UnregisterHotKey(None, PROBE_ID);
    }
    false
}

fn install_keyboard() {
    let hook = unsafe { SetWindowsHookExW(WH_KEYBOARD_LL, Some(keyboard_proc), None, 0) }.ok();
    with(|h| h.keyboard = hook);
}

/// Puts the hooks back (after sleep or the lock screen, Windows may have dropped them).
fn reinstall() {
    if let Some(Some(old)) = with(|h| h.keyboard.take()) {
        unsafe {
            let _ = UnhookWindowsHookEx(old);
        }
    }
    if let Some(Some(old)) = with(|h| h.mouse.take()) {
        unsafe {
            let _ = UnhookWindowsHookEx(old);
        }
    }
    install_keyboard();
    sync_mouse_hook();
}

fn unhook_all() {
    if let Some((keyboard, mouse)) = with(|h| (h.keyboard.take(), h.mouse.take())) {
        for hook in [keyboard, mouse].into_iter().flatten() {
            unsafe {
                let _ = UnhookWindowsHookEx(hook);
            }
        }
    }
    unsafe {
        let _ = UnregisterHotKey(None, QUICK_ID);
    }
}

/// The mouse is watched only while the talk key is held back (to let Space + click
/// through for Figma's pan), so moving the mouse costs nothing the rest of the time.
fn sync_mouse_hook() {
    let Some((wants, has)) = with(|h| {
        h.mouse_asked = false;
        (h.machine.wants_mouse(), h.mouse.is_some())
    }) else {
        return;
    };
    if wants && !has {
        let hook = unsafe { SetWindowsHookExW(WH_MOUSE_LL, Some(mouse_proc), None, 0) }.ok();
        with(|h| h.mouse = hook);
    } else if !wants && has {
        if let Some(Some(hook)) = with(|h| h.mouse.take()) {
            unsafe {
                let _ = UnhookWindowsHookEx(hook);
            }
        }
    }
}

/// Ctrl, Alt, Shift or Win already down: Space is part of a shortcut.
fn modifiers_held(talk_key: u32) -> bool {
    [VK_LCONTROL, VK_RCONTROL, VK_LMENU, VK_RMENU, VK_LSHIFT, VK_RSHIFT, VK_LWIN, VK_RWIN]
        .iter()
        .filter(|vk| u32::from(vk.0) != talk_key)
        .any(|vk| unsafe { GetAsyncKeyState(i32::from(vk.0)) } < 0)
}

unsafe extern "system" fn keyboard_proc(code: i32, wparam: WPARAM, lparam: LPARAM) -> LRESULT {
    if code == HC_ACTION as i32 {
        let kb = unsafe { &*(lparam.0 as *const KBDLLHOOKSTRUCT) };
        let message = wparam.0 as u32;
        let event = KeyEvent {
            vk: kb.vkCode,
            scan: kb.scanCode,
            extended: kb.flags.0 & LLKHF_EXTENDED.0 != 0,
            up: message == WM_KEYUP || message == WM_SYSKEYUP,
        };
        let injected = kb.flags.0 & LLKHF_INJECTED.0 != 0;
        let out = with(|h| {
            let cx = if !injected && !event.up && event.vk == h.machine.config().key {
                Context { modifiers_held: modifiers_held(event.vk), blocked: h.blocked(event.vk) }
            } else {
                Context::default()
            };
            let now = h.now();
            let out = h.machine.key(event, injected, cx, now);
            h.emit(&out.emit);
            ask_for_mouse_hook(h);
            out
        });
        if let Some(out) = out {
            replay(&out.replay);
            if out.swallow {
                return LRESULT(1);
            }
        }
    }
    unsafe { CallNextHookEx(None, code, wparam, lparam) }
}

unsafe extern "system" fn mouse_proc(code: i32, wparam: WPARAM, lparam: LPARAM) -> LRESULT {
    let message = wparam.0 as u32;
    if code == HC_ACTION as i32 && message != WM_MOUSEMOVE {
        let ms = unsafe { &*(lparam.0 as *const MSLLHOOKSTRUCT) };
        let event = MouseEvent {
            message,
            x: ms.pt.x,
            y: ms.pt.y,
            data: ms.mouseData,
            press: matches!(
                message,
                WM_LBUTTONDOWN | WM_RBUTTONDOWN | WM_MBUTTONDOWN | WM_XBUTTONDOWN | WM_MOUSEWHEEL | WM_MOUSEHWHEEL
            ),
        };
        let injected = ms.flags & LLMHF_INJECTED != 0;
        let out = with(|h| {
            let out = h.machine.mouse(event, injected);
            h.emit(&out.emit);
            ask_for_mouse_hook(h);
            out
        });
        if let Some(out) = out {
            replay(&out.replay);
            if out.swallow {
                return LRESULT(1);
            }
        }
    }
    unsafe { CallNextHookEx(None, code, wparam, lparam) }
}

/// Hooks are put on and taken off after the hook returns, never inside it.
fn ask_for_mouse_hook(h: &mut Hooks) {
    if h.machine.wants_mouse() != h.mouse.is_some() && !h.mouse_asked {
        h.mouse_asked = true;
        unsafe {
            let _ = PostThreadMessageW(GetCurrentThreadId(), WM_MOUSE_HOOK, WPARAM(0), LPARAM(0));
        }
    }
}

/// Sends the held-back key (and what came after it) to the app after all.
fn replay(events: &[Replay]) {
    if events.is_empty() {
        return;
    }
    let inputs: Vec<INPUT> = events.iter().filter_map(input).collect();
    unsafe {
        SendInput(&inputs, std::mem::size_of::<INPUT>() as i32);
    }
}

fn input(event: &Replay) -> Option<INPUT> {
    match *event {
        Replay::Key(k) => {
            let mut flags = KEYBD_EVENT_FLAGS(0);
            if k.up {
                flags |= KEYEVENTF_KEYUP;
            }
            if k.extended {
                flags |= KEYEVENTF_EXTENDEDKEY;
            }
            Some(INPUT {
                r#type: INPUT_KEYBOARD,
                Anonymous: INPUT_0 {
                    ki: KEYBDINPUT {
                        wVk: VIRTUAL_KEY(k.vk as u16),
                        wScan: k.scan as u16,
                        dwFlags: flags,
                        time: 0,
                        dwExtraInfo: OURS,
                    },
                },
            })
        }
        Replay::Mouse(m) => {
            let high = m.data >> 16;
            let (flags, data) = match m.message {
                WM_LBUTTONDOWN => (MOUSEEVENTF_LEFTDOWN, 0),
                WM_RBUTTONDOWN => (MOUSEEVENTF_RIGHTDOWN, 0),
                WM_MBUTTONDOWN => (MOUSEEVENTF_MIDDLEDOWN, 0),
                WM_XBUTTONDOWN => (MOUSEEVENTF_XDOWN, high),
                // The wheel's turn is a signed number in the high word.
                WM_MOUSEWHEEL => (MOUSEEVENTF_WHEEL, (high as u16 as i16) as i32 as u32),
                WM_MOUSEHWHEEL => (MOUSEEVENTF_HWHEEL, (high as u16 as i16) as i32 as u32),
                _ => return None,
            };
            Some(INPUT {
                r#type: INPUT_MOUSE,
                Anonymous: INPUT_0 {
                    mi: MOUSEINPUT { dx: 0, dy: 0, mouseData: data, dwFlags: flags, time: 0, dwExtraInfo: OURS },
                },
            })
        }
    }
}

fn full_screen_now() -> bool {
    matches!(
        unsafe { SHQueryUserNotificationState() },
        Ok(state) if state == QUNS_BUSY || state == QUNS_RUNNING_D3D_FULL_SCREEN || state == QUNS_PRESENTATION_MODE
    )
}

/// A hidden window on the key thread that hears sleep, wake, lock and unlock.
fn events_window() -> Option<HWND> {
    unsafe {
        let instance = GetModuleHandleW(None).ok()?;
        let class = WNDCLASSW {
            lpfnWndProc: Some(events_proc),
            hInstance: instance.into(),
            lpszClassName: w!("KuboShellEvents"),
            ..Default::default()
        };
        RegisterClassW(&class);
        let hwnd = CreateWindowExW(
            WS_EX_TOOLWINDOW,
            w!("KuboShellEvents"),
            w!("Kubo"),
            WS_OVERLAPPED,
            0,
            0,
            0,
            0,
            None,
            None,
            Some(instance.into()),
            None,
        )
        .ok()?;
        let _ = WTSRegisterSessionNotification(hwnd, NOTIFY_FOR_THIS_SESSION);
        // Laptops with Modern Standby tell only windows that asked.
        let _ = RegisterSuspendResumeNotification(HANDLE(hwnd.0), DEVICE_NOTIFY_WINDOW_HANDLE);
        Some(hwnd)
    }
}

unsafe extern "system" fn events_proc(hwnd: HWND, msg: u32, wparam: WPARAM, lparam: LPARAM) -> LRESULT {
    match msg {
        WM_POWERBROADCAST => {
            match wparam.0 as u32 {
                PBT_APMSUSPEND => {
                    with(|h| {
                        if !h.asleep {
                            h.asleep = true;
                            h.machine.reset();
                            (h.sink)(Event::Power("suspend"));
                        }
                    });
                }
                PBT_APMRESUMEAUTOMATIC | PBT_APMRESUMESUSPEND => {
                    let woke = with(|h| std::mem::replace(&mut h.asleep, false)).unwrap_or(false);
                    if woke {
                        reinstall();
                        with(|h| (h.sink)(Event::Power("resume")));
                    }
                }
                _ => {}
            }
            LRESULT(1)
        }
        WM_WTSSESSION_CHANGE => {
            match wparam.0 as u32 {
                WTS_SESSION_LOCK => {
                    with(|h| h.machine.reset());
                }
                WTS_SESSION_UNLOCK => reinstall(),
                _ => {}
            }
            LRESULT(0)
        }
        _ => unsafe { DefWindowProcW(hwnd, msg, wparam, lparam) },
    }
}

// -- Kubo's windows ---------------------------------------------------------------

/// Shows a window on top without taking the focus from the app in front.
pub fn show_quietly(hwnd: HWND) {
    unsafe {
        let _ = ShowWindow(hwnd, SW_SHOWNOACTIVATE);
        let _ = SetWindowPos(hwnd, Some(HWND_TOPMOST), 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE);
    }
}

pub fn hide(hwnd: HWND) {
    unsafe {
        let _ = ShowWindow(hwnd, SW_HIDE);
    }
}

/// Moves and sizes a window in one step (no flicker as the orb grows), on top,
/// without taking the focus.
pub fn set_bounds(hwnd: HWND, r: Rect) {
    unsafe {
        let _ = SetWindowPos(hwnd, Some(HWND_TOPMOST), r.x, r.y, r.w, r.h, SWP_NOACTIVATE);
    }
}

/// Opens a web link in the student's browser, or Windows' mic settings.
pub fn open_outside(target: &str) {
    unsafe {
        ShellExecuteW(None, w!("open"), &HSTRING::from(target), None, None, SW_SHOWNORMAL);
    }
}

/// Lets Kubo's own pages (the orb, the app) use the microphone without WebView2's
/// prompt: the student turned Kubo on and holds the key to talk, and the orb shows
/// the mic whenever it is open. Any other page, or anything but the mic, gets the
/// usual prompt.
pub fn allow_mic(window: &tauri::WebviewWindow, origin: &'static str) {
    use webview2_com::Microsoft::Web::WebView2::Win32::{
        ICoreWebView2, ICoreWebView2PermissionRequestedEventArgs, COREWEBVIEW2_PERMISSION_KIND,
        COREWEBVIEW2_PERMISSION_KIND_MICROPHONE, COREWEBVIEW2_PERMISSION_STATE_ALLOW,
    };
    use webview2_com::PermissionRequestedEventHandler;

    let _ = window.with_webview(move |webview| unsafe {
        let Ok(core) = webview.controller().CoreWebView2() else { return };
        let handler = PermissionRequestedEventHandler::create(Box::new(
            move |_: Option<ICoreWebView2>, args: Option<ICoreWebView2PermissionRequestedEventArgs>| {
                let Some(args) = args else { return Ok(()) };
                let mut kind = COREWEBVIEW2_PERMISSION_KIND::default();
                args.PermissionKind(&mut kind)?;
                let mut uri = PWSTR::null();
                args.Uri(&mut uri)?;
                let uri = webview2_com::take_pwstr(uri);
                if kind == COREWEBVIEW2_PERMISSION_KIND_MICROPHONE && same_origin(&uri, origin) {
                    args.SetState(COREWEBVIEW2_PERMISSION_STATE_ALLOW)?;
                }
                Ok(())
            },
        ));
        let mut token = 0i64;
        let _ = core.add_PermissionRequested(&handler, &mut token);
    });
}

/// `uri` is a page of `origin` ("http://127.0.0.1:8000"), not a look-alike host.
pub fn same_origin(uri: &str, origin: &str) -> bool {
    uri.strip_prefix(origin).is_some_and(|rest| rest.is_empty() || rest.starts_with('/'))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_kubos_own_pages_get_the_mic() {
        let origin = "http://127.0.0.1:8000";
        assert!(same_origin("http://127.0.0.1:8000/orb", origin));
        assert!(same_origin("http://127.0.0.1:8000", origin));
        assert!(!same_origin("http://127.0.0.1:80001/orb", origin));
        assert!(!same_origin("http://127.0.0.1:8000.evil.example/orb", origin));
        assert!(!same_origin("https://example.com/http://127.0.0.1:8000/", origin));
    }

    #[test]
    fn replays_keys_and_clicks_as_they_came() {
        let space = KeyEvent { vk: 0x20, scan: 0x39, extended: false, up: true };
        let INPUT { r#type, Anonymous } = input(&Replay::Key(space)).unwrap();
        assert_eq!(r#type, INPUT_KEYBOARD);
        let ki = unsafe { Anonymous.ki };
        assert_eq!((ki.wVk.0, ki.wScan, ki.dwFlags), (0x20, 0x39, KEYEVENTF_KEYUP));

        let wheel_down =
            MouseEvent { message: WM_MOUSEWHEEL, x: 0, y: 0, data: (-120i16 as u16 as u32) << 16, press: true };
        let mi = unsafe { input(&Replay::Mouse(wheel_down)).unwrap().Anonymous.mi };
        assert_eq!((mi.dwFlags, mi.mouseData as i32), (MOUSEEVENTF_WHEEL, -120));

        let moved = MouseEvent { message: WM_MOUSEMOVE, x: 0, y: 0, data: 0, press: false };
        assert!(input(&Replay::Mouse(moved)).is_none());
    }
}
