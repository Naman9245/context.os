//! Kubo's desktop shell (F2, docs/prd/F2-anywhere.md): Kubo from anywhere.
//!
//! It starts with Windows and stays in the tray. It watches the talk key in every
//! app (keys.rs, win.rs), keeps Kubo's server running (server.rs) and talks to it
//! (link.rs), and holds Kubo's windows: the orb (/orb, on top, never taking the
//! focus), the app (/), and the quick-type box (/quick). The pages come from Kubo's
//! server, so the shell holds no copy of the interface; until the server answers,
//! the app window shows a small "starting" page.

mod keys;
mod link;
mod orb;
#[cfg(not(windows))]
mod other;
mod server;
mod store;
#[cfg(windows)]
mod win;

use std::path::PathBuf;
use std::process::Child;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Duration;

use serde_json::{json, Value};
use tauri::menu::{CheckMenuItem, Menu, MenuEvent, MenuItem, PredefinedMenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIcon, TrayIconBuilder, TrayIconEvent};
use tauri::webview::NewWindowResponse;
use tauri::{AppHandle, Manager, RunEvent, Url, WebviewUrl, WebviewWindow, WebviewWindowBuilder, WindowEvent, Wry};
use tauri_plugin_autostart::{MacosLauncher, ManagerExt};
use tokio::sync::{mpsc, Notify};

use crate::link::FromServer;
use crate::orb::Rect;
#[cfg(not(windows))]
use crate::other::{Command, Event, Keys};
use crate::store::Store;
#[cfg(windows)]
use crate::win::{Command, Event, Keys};

/// Kubo's server: the orb, the app and the quick-type box are its pages.
const ORIGIN: &str = "http://127.0.0.1:8000";
/// The same for every window: WebView2 runs one browser for all of them, and it
/// refuses a window that asks for different flags. Tauri's own defaults, plus:
/// the orb may play Kubo's voice without a click, and keeps running while hidden.
const BROWSER_ARGS: &str =
    "--disable-features=msWebOOUI,msPdfOOUI,msSmartScreenProtection,CalculateNativeWinOcclusion \
     --autoplay-policy=no-user-gesture-required --disable-background-timer-throttling \
     --disable-renderer-backgrounding";
/// Added with KUBO_TEST_MEDIA=1 (scripts/soak.py --shell): a fake microphone and no
/// sound, so a test that runs for hours never hears the room or plays anything.
const TEST_MEDIA_ARGS: &str = " --use-fake-device-for-media-stream --mute-audio";
/// How long the orb stays up after the server went away mid-turn (it says so).
const LOST_MS: u64 = 7000;

/// The flags for every window: the same in each, as WebView2 shares one browser.
fn browser_args() -> String {
    let test_media = std::env::var("KUBO_TEST_MEDIA").is_ok_and(|v| v == "1");
    if test_media {
        format!("{BROWSER_ARGS}{TEST_MEDIA_ARGS}")
    } else {
        BROWSER_ARGS.to_string()
    }
}

#[derive(Clone, Debug, Default, PartialEq)]
enum ServerView {
    #[default]
    Starting,
    Up,
    Down(Option<String>),
}

#[derive(Default)]
struct View {
    server: ServerView,
    connected: bool,
    phase: String,
    live: bool,
    visible: bool,
    hint: String,
    autostart: bool,
    key_taken: bool,
    quick_taken: bool,
    /// The orb's size in CSS pixels, as its page last measured it.
    orb_size: (f64, f64),
    /// Where the shell last put the orb (so a move from anywhere else is a drag).
    orb_at: Option<(i32, i32)>,
}

struct TrayItems {
    tray: TrayIcon<Wry>,
    mic: CheckMenuItem<Wry>,
    pause: CheckMenuItem<Wry>,
    autostart: CheckMenuItem<Wry>,
}

struct Shell {
    outbox: mpsc::UnboundedSender<Value>,
    store_path: PathBuf,
    store: Mutex<Store>,
    view: Mutex<View>,
    keys: Mutex<Option<Keys>>,
    tray: Mutex<Option<TrayItems>>,
    server: Arc<Mutex<Option<Child>>>,
    lost: Arc<Notify>,
    /// Counters that let a later event cancel a delayed one (saving a drag, hiding the orb).
    moves: AtomicU64,
    losses: AtomicU64,
}

impl Shell {
    fn send(&self, message: Value) {
        let _ = self.outbox.send(message);
    }

    fn keys(&self, command: Command) {
        if let Some(keys) = self.keys.lock().unwrap().as_ref() {
            keys.send(command);
        }
    }

    fn save(&self) {
        let store = self.store.lock().unwrap().clone();
        if let Err(e) = store.save(&self.store_path) {
            eprintln!("Kubo couldn't save its settings: {e}");
        }
    }

    fn server_up(&self) -> bool {
        self.view.lock().unwrap().server == ServerView::Up
    }

    fn info(&self) -> Value {
        let v = self.view.lock().unwrap();
        json!({"type": "info", "autostart": v.autostart, "key_taken": v.key_taken, "quick_taken": v.quick_taken})
    }
}

fn page(path: &str) -> Url {
    Url::parse(&format!("{ORIGIN}{path}")).expect("a page of Kubo's server")
}

fn is_ours(url: &Url) -> bool {
    url.as_str() == ORIGIN || url.as_str().starts_with(&format!("{ORIGIN}/"))
}

/// The bundled "starting" page (tauri.localhost on Windows, tauri:// elsewhere).
fn on_starting_page(window: &WebviewWindow) -> bool {
    window.url().is_ok_and(|u| u.scheme() == "tauri" || u.host_str() == Some("tauri.localhost"))
}

fn open_outside(url: &str) {
    #[cfg(windows)]
    win::open_outside(url);
    #[cfg(not(windows))]
    {
        let _ = std::process::Command::new("xdg-open").arg(url).spawn();
    }
}

/// Links in the app that lead off Kubo's server open in the student's browser.
fn leave_for_browser(url: &Url) {
    if matches!(url.scheme(), "http" | "https") {
        open_outside(url.as_str());
    }
}

// -- windows ------------------------------------------------------------------------

/// The app window: shows it (making it if needed), at `path` when given.
fn open_main(app: &AppHandle, path: Option<&str>) {
    let shell = app.state::<Shell>();
    let up = shell.server_up();
    let target = path.and_then(link::app_path);
    if let Some(window) = app.get_webview_window("main") {
        if up && (target.is_some() || on_starting_page(&window)) {
            let _ = window.navigate(page(target.unwrap_or("/")));
        }
        let _ = window.unminimize();
        let _ = window.show();
        let _ = window.set_focus();
        return;
    }
    let url = if up { WebviewUrl::External(page(target.unwrap_or("/"))) } else { WebviewUrl::App("index.html".into()) };
    let built = WebviewWindowBuilder::new(app, "main", url)
        .title("Kubo")
        .inner_size(1200.0, 820.0)
        .min_inner_size(380.0, 520.0)
        .additional_browser_args(&browser_args())
        .on_navigation(|url| {
            let stay = is_ours(url) || url.scheme() == "tauri" || url.host_str() == Some("tauri.localhost");
            if !stay {
                leave_for_browser(url);
            }
            stay
        })
        .on_new_window(|url, _| {
            leave_for_browser(&url);
            NewWindowResponse::Deny
        })
        .build();
    match built {
        Ok(window) => {
            #[cfg(windows)]
            win::allow_mic(&window, ORIGIN);
            let _ = window.set_focus();
            if !up {
                show_server_status(app);
            }
        }
        Err(e) => eprintln!("Kubo couldn't open its window: {e}"),
    }
}

/// The orb: made once the server answers, hidden until a turn starts.
fn make_orb(app: &AppHandle) {
    if let Some(orb) = app.get_webview_window("orb") {
        // The server may have restarted with new pages.
        let _ = orb.navigate(page("/orb"));
        return;
    }
    let built = WebviewWindowBuilder::new(app, "orb", WebviewUrl::External(page("/orb")))
        .title("Kubo")
        .inner_size(376.0, 140.0)
        .decorations(false)
        .transparent(true)
        .shadow(false)
        .resizable(false)
        .always_on_top(true)
        .skip_taskbar(true)
        .focusable(false)
        .focused(false)
        .visible(false)
        .additional_browser_args(&browser_args())
        .on_navigation(is_ours)
        .on_new_window(|_, _| NewWindowResponse::Deny)
        .build();
    match built {
        Ok(_orb) => {
            #[cfg(windows)]
            win::allow_mic(&_orb, ORIGIN);
            app.state::<Shell>().view.lock().unwrap().orb_size = (376.0, 140.0);
            place_orb(app);
        }
        Err(e) => eprintln!("Kubo couldn't make its orb: {e}"),
    }
}

/// The quick-type box (F2.10): made hidden, shown by its key.
fn make_quick(app: &AppHandle) {
    if app.get_webview_window("quick").is_some() {
        return;
    }
    let built = WebviewWindowBuilder::new(app, "quick", WebviewUrl::External(page("/quick")))
        .title("Kubo: type a command")
        .inner_size(600.0, 92.0)
        .decorations(false)
        .transparent(true)
        .shadow(false)
        .resizable(false)
        .always_on_top(true)
        .skip_taskbar(true)
        .center()
        // Made hidden and without the focus: it takes the focus only when its key shows it.
        .focused(false)
        .visible(false)
        .additional_browser_args(&browser_args())
        .on_navigation(is_ours)
        .on_new_window(|_, _| NewWindowResponse::Deny)
        .build();
    if let Err(e) = built {
        eprintln!("Kubo couldn't make its quick-type box: {e}");
    }
}

fn show_quick(app: &AppHandle) {
    let Some(quick) = app.get_webview_window("quick") else { return };
    let _ = quick.center();
    let _ = quick.show();
    let _ = quick.set_focus();
}

/// Puts the orb where it belongs for its size (orb.rs).
fn place_orb(app: &AppHandle) {
    let Some(orb_window) = app.get_webview_window("orb") else { return };
    let shell = app.state::<Shell>();
    let (w, h) = shell.view.lock().unwrap().orb_size;
    let corner = shell.store.lock().unwrap().orb_corner;
    let monitor = corner
        .and_then(|(x, y)| app.monitor_from_point(f64::from(x - 1), f64::from(y - 1)).ok().flatten())
        .or_else(|| app.primary_monitor().ok().flatten());
    let Some(monitor) = monitor else { return };
    let scale = monitor.scale_factor();
    let area = monitor.work_area();
    let work = Rect { x: area.position.x, y: area.position.y, w: area.size.width as i32, h: area.size.height as i32 };
    let size = ((w * scale).ceil() as i32, (h * scale).ceil() as i32);
    let r = orb::place(work, scale, size, corner);
    shell.view.lock().unwrap().orb_at = Some((r.x, r.y));
    #[cfg(windows)]
    if let Ok(hwnd) = orb_window.hwnd() {
        win::set_bounds(hwnd, r);
    }
    #[cfg(not(windows))]
    {
        let _ = orb_window.set_size(tauri::PhysicalSize::new(r.w as u32, r.h as u32));
        let _ = orb_window.set_position(tauri::PhysicalPosition::new(r.x, r.y));
    }
}

fn show_orb(app: &AppHandle, visible: bool) {
    let handle = app.clone();
    let _ = app.run_on_main_thread(move || {
        let Some(orb_window) = handle.get_webview_window("orb") else { return };
        if visible {
            place_orb(&handle);
        }
        #[cfg(windows)]
        if let Ok(hwnd) = orb_window.hwnd() {
            if visible {
                win::show_quietly(hwnd);
            } else {
                win::hide(hwnd);
            }
        }
        #[cfg(not(windows))]
        {
            let _ = if visible { orb_window.show() } else { orb_window.hide() };
        }
    });
}

/// The starting page says how the server is doing.
fn show_server_status(app: &AppHandle) {
    let Some(window) = app.get_webview_window("main") else { return };
    if !on_starting_page(&window) {
        return;
    }
    let (status, problem) = match app.state::<Shell>().view.lock().unwrap().server.clone() {
        ServerView::Starting => ("Waking up the server on this laptop...".to_string(), String::new()),
        ServerView::Up => ("Ready.".to_string(), String::new()),
        ServerView::Down(None) => ("Starting the server again...".to_string(), String::new()),
        ServerView::Down(Some(problem)) => ("Kubo's server isn't running.".to_string(), problem),
    };
    let js = format!(
        "document.getElementById('status').textContent = {}; \
         const p = document.getElementById('problem'); p.textContent = {}; p.classList.toggle('show', {});",
        json!(status),
        json!(problem),
        !problem.is_empty()
    );
    let _ = window.eval(js);
}

// -- the tray -----------------------------------------------------------------------

fn tray_image(name: &str) -> Option<tauri::image::Image<'static>> {
    let bytes: &'static [u8] = match name {
        "live" => include_bytes!("../icons/tray-live.png"),
        "off" => include_bytes!("../icons/tray-off.png"),
        _ => include_bytes!("../icons/tray.png"),
    };
    tauri::image::Image::from_bytes(bytes).ok()
}

fn make_tray(app: &AppHandle) -> tauri::Result<()> {
    let shell = app.state::<Shell>();
    let (mic_on, paused) = {
        let s = shell.store.lock().unwrap();
        (!s.mic_off, s.paused)
    };
    let autostart = shell.view.lock().unwrap().autostart;
    let open = MenuItem::with_id(app, "open", "Open Kubo", true, None::<&str>)?;
    let mic = CheckMenuItem::with_id(app, "mic", "Microphone on", true, mic_on, None::<&str>)?;
    let pause = CheckMenuItem::with_id(app, "pause", "Pause Kubo", true, paused, None::<&str>)?;
    let settings = MenuItem::with_id(app, "settings", "Settings...", true, None::<&str>)?;
    let starts = if cfg!(windows) { "Start with Windows" } else { "Start at login" };
    let autostart_item = CheckMenuItem::with_id(app, "autostart", starts, true, autostart, None::<&str>)?;
    let quit = MenuItem::with_id(app, "quit", "Quit Kubo", true, None::<&str>)?;
    let menu = Menu::with_items(
        app,
        &[
            &open,
            &PredefinedMenuItem::separator(app)?,
            &mic,
            &pause,
            &settings,
            &autostart_item,
            &PredefinedMenuItem::separator(app)?,
            &quit,
        ],
    )?;
    let mut builder = TrayIconBuilder::with_id("kubo")
        .tooltip("Kubo: starting")
        .menu(&menu)
        .show_menu_on_left_click(false)
        .on_menu_event(on_menu)
        .on_tray_icon_event(|tray, event| {
            if let TrayIconEvent::Click { button: MouseButton::Left, button_state: MouseButtonState::Up, .. } = event {
                open_main(tray.app_handle(), None);
            }
        });
    if let Some(icon) = tray_image("off") {
        builder = builder.icon(icon);
    }
    let tray = builder.build(app)?;
    *shell.tray.lock().unwrap() = Some(TrayItems { tray, mic, pause, autostart: autostart_item });
    Ok(())
}

fn on_menu(app: &AppHandle, event: MenuEvent) {
    let shell = app.state::<Shell>();
    match event.id().as_ref() {
        "open" => open_main(app, None),
        "settings" => open_main(app, Some("/settings#talk")),
        "mic" => {
            let on = {
                let mut s = shell.store.lock().unwrap();
                s.mic_off = !s.mic_off;
                !s.mic_off
            };
            shell.save();
            shell.send(json!({"type": "mic", "on": on}));
        }
        "pause" => {
            let paused = {
                let mut s = shell.store.lock().unwrap();
                s.paused = !s.paused;
                s.paused
            };
            shell.save();
            shell.keys(Command::Paused(paused));
            shell.send(json!({"type": "pause", "on": paused}));
        }
        "autostart" => {
            let on = !shell.view.lock().unwrap().autostart;
            set_autostart(app, on);
        }
        "quit" => app.exit(0),
        _ => {}
    }
    refresh_tray(app);
}

fn set_autostart(app: &AppHandle, on: bool) {
    let launcher = app.autolaunch();
    let done = if on { launcher.enable() } else { launcher.disable() };
    if let Err(e) = done {
        eprintln!("Kubo couldn't change starting with the laptop: {e}");
    }
    let shell = app.state::<Shell>();
    shell.view.lock().unwrap().autostart = launcher.is_enabled().unwrap_or(on);
    shell.send(shell.info());
}

/// The tray's icon, tooltip and ticks say how Kubo is: ready, busy, off or starting.
fn refresh_tray(app: &AppHandle) {
    let shell = app.state::<Shell>();
    let (mic_off, paused) = {
        let s = shell.store.lock().unwrap();
        (s.mic_off, s.paused)
    };
    let (icon, tip, autostart) = {
        let v = shell.view.lock().unwrap();
        let (icon, tip) = match &v.server {
            ServerView::Starting => ("off", "starting".to_string()),
            ServerView::Down(Some(_)) => ("off", "its server isn't running".to_string()),
            ServerView::Down(None) => ("off", "starting again".to_string()),
            ServerView::Up if paused => ("off", "paused".to_string()),
            ServerView::Up if mic_off => ("off", "microphone off".to_string()),
            ServerView::Up if v.live => (
                "live",
                match v.phase.as_str() {
                    "listening" => "listening",
                    "speaking" => "speaking",
                    _ => "working on it",
                }
                .to_string(),
            ),
            ServerView::Up if v.hint.is_empty() => ("ready", "ready".to_string()),
            ServerView::Up if v.key_taken => ("ready", format!("{} (another app uses this key)", v.hint)),
            ServerView::Up => ("ready", v.hint.clone()),
        };
        (icon, format!("Kubo: {tip}"), v.autostart)
    };
    let tray = shell.tray.lock().unwrap();
    if let Some(items) = tray.as_ref() {
        let _ = items.tray.set_icon(tray_image(icon));
        let _ = items.tray.set_tooltip(Some(tip));
        let _ = items.mic.set_checked(!mic_off);
        let _ = items.pause.set_checked(paused);
        let _ = items.autostart.set_checked(autostart);
    }
}

// -- the server and the line to it ----------------------------------------------------

fn on_server(app: &AppHandle, event: server::Event) {
    let shell = app.state::<Shell>();
    shell.view.lock().unwrap().server = match &event {
        server::Event::Starting => ServerView::Starting,
        server::Event::Up { .. } => ServerView::Up,
        server::Event::Down { problem } => ServerView::Down(problem.clone()),
    };
    if let server::Event::Up { .. } = event {
        let handle = app.clone();
        let _ = app.run_on_main_thread(move || {
            make_orb(&handle);
            make_quick(&handle);
            if let Some(main) = handle.get_webview_window("main") {
                if on_starting_page(&main) {
                    let _ = main.navigate(page("/"));
                }
            }
        });
    } else {
        let handle = app.clone();
        let _ = app.run_on_main_thread(move || show_server_status(&handle));
    }
    refresh_tray(app);
}

fn on_message(app: &AppHandle, message: FromServer) {
    let shell = app.state::<Shell>();
    match message {
        FromServer::Prefs(prefs) => {
            shell.keys(Command::Config(prefs.config().unwrap_or_default()));
            shell.keys(Command::Quick(link::parse_combo(&prefs.quick_key)));
            shell.view.lock().unwrap().hint = prefs.hint();
            refresh_tray(app);
        }
        FromServer::State(state) => {
            shell.keys(Command::Live(state.live));
            let changed = {
                let mut v = shell.view.lock().unwrap();
                let changed = v.visible != state.visible || v.live != state.live || v.phase != state.phase;
                v.live = state.live;
                v.phase = state.phase.clone();
                let shown = v.visible != state.visible;
                v.visible = state.visible;
                if shown {
                    shell.losses.fetch_add(1, Ordering::SeqCst);
                }
                (changed, shown)
            };
            if changed.1 {
                show_orb(app, state.visible);
            }
            if changed.0 {
                refresh_tray(app);
            }
        }
        FromServer::Shell(command) => {
            if let Some(on) = command.autostart {
                set_autostart(app, on);
            }
            if command.reset_orb == Some(true) {
                shell.store.lock().unwrap().orb_corner = None;
                shell.save();
                let handle = app.clone();
                let _ = app.run_on_main_thread(move || place_orb(&handle));
            }
            refresh_tray(app);
        }
        FromServer::Open(open) => {
            let handle = app.clone();
            if let Some(path) = open.path.as_deref().and_then(link::app_path).map(str::to_string) {
                let _ = app.run_on_main_thread(move || open_main(&handle, Some(&path)));
            } else if open.uri.as_deref() == Some(link::MIC_SETTINGS) {
                open_outside(link::MIC_SETTINGS);
            }
        }
        FromServer::Pong | FromServer::Other => {}
    }
}

fn on_connection(app: &AppHandle, up: bool) {
    let shell = app.state::<Shell>();
    shell.keys(Command::Connected(up));
    let was_visible = {
        let mut v = shell.view.lock().unwrap();
        v.connected = up;
        if !up {
            v.live = false;
        }
        v.visible
    };
    if up {
        shell.send(shell.info());
        return;
    }
    shell.keys(Command::Live(false));
    shell.lost.notify_one();
    if was_visible {
        // The orb says the server stopped; it goes after a while if nothing new comes.
        let loss = shell.losses.fetch_add(1, Ordering::SeqCst) + 1;
        let handle = app.clone();
        tauri::async_runtime::spawn(async move {
            tokio::time::sleep(Duration::from_millis(LOST_MS)).await;
            let shell = handle.state::<Shell>();
            if shell.losses.load(Ordering::SeqCst) == loss {
                shell.view.lock().unwrap().visible = false;
                show_orb(&handle, false);
            }
        });
    }
    refresh_tray(app);
}

fn on_key_event(app: &AppHandle, event: Event) {
    let shell = app.state::<Shell>();
    match event {
        Event::Key(emit, at) => shell.send(link::key_message(emit, at)),
        Event::Power(what) => shell.send(json!({"type": "power", "event": what})),
        Event::Quick => {
            let handle = app.clone();
            let _ = app.run_on_main_thread(move || show_quick(&handle));
        }
        Event::KeyTaken(taken) => {
            shell.view.lock().unwrap().key_taken = taken;
            shell.send(shell.info());
            refresh_tray(app);
        }
        Event::QuickTaken(taken) => {
            shell.view.lock().unwrap().quick_taken = taken;
            shell.send(shell.info());
        }
    }
}

// -- commands from Kubo's pages (capabilities/remote.json) ----------------------------

/// The orb's page measured itself: fit its window to it, in CSS pixels.
#[tauri::command]
fn orb_layout(window: WebviewWindow, width: f64, height: f64) {
    if window.label() != "orb" || !width.is_finite() || !height.is_finite() {
        return;
    }
    let app = window.app_handle();
    app.state::<Shell>().view.lock().unwrap().orb_size = (width.clamp(80.0, 800.0), height.clamp(40.0, 1000.0));
    place_orb(app);
}

/// The quick-type box sent its command, or Esc was pressed.
#[tauri::command]
fn quick_hide(window: WebviewWindow) {
    if window.label() == "quick" {
        let _ = window.hide();
    }
}

fn on_window_event(window: &tauri::Window, event: &WindowEvent) {
    match (window.label(), event) {
        ("quick", WindowEvent::Focused(false)) => {
            let _ = window.hide();
        }
        ("orb", WindowEvent::Moved(position)) => {
            let app = window.app_handle();
            let shell = app.state::<Shell>();
            let at = (position.x, position.y);
            {
                let mut v = shell.view.lock().unwrap();
                if v.orb_at == Some(at) {
                    return; // the shell put it there
                }
                v.orb_at = Some(at);
            }
            // The student dragged it: remember its corner, once it stops moving.
            let Ok(size) = window.outer_size() else { return };
            let dragged = Rect { x: at.0, y: at.1, w: size.width as i32, h: size.height as i32 };
            shell.store.lock().unwrap().orb_corner = Some(dragged.corner());
            let moved = shell.moves.fetch_add(1, Ordering::SeqCst) + 1;
            let handle = app.clone();
            tauri::async_runtime::spawn(async move {
                tokio::time::sleep(Duration::from_millis(600)).await;
                let shell = handle.state::<Shell>();
                if shell.moves.load(Ordering::SeqCst) == moved {
                    shell.save();
                }
            });
        }
        _ => {}
    }
}

pub fn run() {
    let attach_only = std::env::var("KUBO_ATTACH").is_ok_and(|v| v == "1");
    let app = tauri::Builder::default()
        // First: a second copy hands over to this one and quits.
        .plugin(tauri_plugin_single_instance::init(|app, args, _cwd| {
            if !args.iter().any(|a| a == "--autostart") {
                open_main(app, None);
            }
        }))
        .plugin(tauri_plugin_autostart::init(MacosLauncher::LaunchAgent, Some(vec!["--autostart"])))
        .invoke_handler(tauri::generate_handler![orb_layout, quick_hide])
        .on_window_event(on_window_event)
        .setup(move |app| {
            let handle = app.handle().clone();
            let config_dir = app.path().app_config_dir()?;
            let log_dir = app.path().app_log_dir()?;
            let _ = std::fs::create_dir_all(&log_dir);
            let store_path = config_dir.join("shell.json");
            let mut store = Store::load(&store_path);

            // Kubo starts with Windows unless the student turned that off. Only real
            // builds turn it on: a debug build would register target/debug.
            if !store.autostart_offered && !cfg!(debug_assertions) {
                let _ = app.autolaunch().enable();
                store.autostart_offered = true;
                let _ = store.save(&store_path);
            }
            let autostart = app.autolaunch().is_enabled().unwrap_or(false);

            let (outbox, outgoing) = mpsc::unbounded_channel();
            let shell = Shell {
                outbox,
                store_path,
                store: Mutex::new(store.clone()),
                view: Mutex::new(View { autostart, ..View::default() }),
                keys: Mutex::new(None),
                tray: Mutex::new(None),
                server: Arc::new(Mutex::new(None)),
                lost: Arc::new(Notify::new()),
                moves: AtomicU64::new(0),
                losses: AtomicU64::new(0),
            };
            let (child, lost) = (shell.server.clone(), shell.lost.clone());
            app.manage(shell);
            make_tray(&handle)?;

            let sink = {
                let handle = handle.clone();
                move |event: Event| on_key_event(&handle, event)
            };
            #[cfg(windows)]
            let keys = Keys::start(sink).map_err(|e| e.to_string());
            #[cfg(not(windows))]
            let keys = Keys::start(&handle, sink);
            match keys {
                Ok(keys) => {
                    keys.send(Command::Paused(store.paused));
                    *app.state::<Shell>().keys.lock().unwrap() = Some(keys);
                }
                Err(e) => eprintln!("Kubo can't watch the talk key: {e}"),
            }

            if !std::env::args().any(|a| a == "--autostart") {
                open_main(&handle, None);
            }

            let exe_dir = std::env::current_exe().ok().and_then(|p| p.parent().map(PathBuf::from)).unwrap_or_default();
            let supervisor = server::Supervisor {
                address: server::ADDRESS.to_string(),
                backend: server::find_backend(std::env::var_os("KUBO_BACKEND").map(PathBuf::from), &exe_dir),
                attach_only,
                child,
                lost,
                output: Some(log_dir.join("server-output.log")),
            };
            let on_up = handle.clone();
            tauri::async_runtime::spawn(async move {
                supervisor.run(|event| on_server(&on_up, event)).await;
            });

            let (h1, h2, h3) = (handle.clone(), handle.clone(), handle.clone());
            tauri::async_runtime::spawn(link::run(
                format!("ws://{}/api/talk/shell", server::ADDRESS),
                outgoing,
                move || {
                    let shell = h1.state::<Shell>();
                    let s = shell.store.lock().unwrap().clone();
                    let autostart = shell.view.lock().unwrap().autostart;
                    json!({
                        "type": "hello",
                        "version": env!("CARGO_PKG_VERSION"),
                        "platform": std::env::consts::OS,
                        "mic": !s.mic_off,
                        "paused": s.paused,
                        "autostart": autostart,
                    })
                },
                move |message| on_message(&h2, message),
                move |up| on_connection(&h3, up),
            ));
            refresh_tray(&handle);
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("Kubo's desktop app couldn't start");

    app.run(|app, event| match event {
        // Closing the last window keeps Kubo in the tray; only Quit ends it.
        RunEvent::ExitRequested { code: None, api, .. } => api.prevent_exit(),
        RunEvent::Exit => {
            let shell = app.state::<Shell>();
            *shell.keys.lock().unwrap() = None;
            server::stop_ours(&shell.server);
        }
        _ => {}
    });
}
