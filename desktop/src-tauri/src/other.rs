//! Linux (F2.12, and any system but Windows): the talk key is a shortcut the
//! desktop hands to Kubo, Ctrl+Alt+Space. Held, Kubo listens; let go, it answers.
//! X11 tells an app a shortcut's press and release. Wayland keeps keys from other
//! apps: the shortcut reaches Kubo only while an X11 app is in front, and the tray
//! and the app still work (docs/ARCHITECTURE.md section 13). Holding Space alone
//! needs Windows' key hooks.

use std::sync::{Arc, Mutex};
use std::time::{SystemTime, UNIX_EPOCH};

use tauri::{AppHandle, Manager};
use tauri_plugin_global_shortcut::{GlobalShortcutExt, Shortcut, ShortcutState};

use crate::keys::{self, Emit};
use crate::link::Combo;

pub const TALK: &str = "Ctrl+Alt+Space";

/// What the rest of the shell tells the keys (as on Windows).
#[allow(dead_code)] // Config and Live are for Windows' key machine: nothing reads them here
pub enum Command {
    Config(keys::Config),
    Live(bool),
    Paused(bool),
    Connected(bool),
    Quick(Option<Combo>),
}

/// What the keys tell the rest of the shell (as on Windows).
#[allow(dead_code)] // only Windows reports sleeping and waking (Power)
#[derive(Debug)]
pub enum Event {
    Key(Emit, f64),
    Power(&'static str),
    Quick,
    KeyTaken(bool),
    QuickTaken(bool),
}

#[derive(Default)]
struct Flags {
    paused: bool,
    connected: bool,
    talking: bool,
    quick: Option<Shortcut>,
}

pub struct Keys {
    app: AppHandle,
    flags: Arc<Mutex<Flags>>,
    sink: Arc<dyn Fn(Event) + Send + Sync>,
}

fn wall_ms() -> f64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs_f64() * 1000.0).unwrap_or(0.0)
}

/// "Ctrl+Alt+K" as the shortcut library writes it (Win is Super there).
fn accelerator(combo: &Combo) -> Option<String> {
    let key = match combo.key {
        0x20 => "Space".to_string(),
        k @ (0x30..=0x39 | 0x41..=0x5A) => char::from_u32(k)?.to_string(),
        k if (keys::vk::F1..keys::vk::F1 + 24).contains(&k) => format!("F{}", k - keys::vk::F1 + 1),
        _ => return None,
    };
    let mut parts = vec![];
    for (on, name) in [(combo.ctrl, "Ctrl"), (combo.alt, "Alt"), (combo.shift, "Shift"), (combo.win, "Super")] {
        if on {
            parts.push(name.to_string());
        }
    }
    parts.push(key);
    Some(parts.join("+"))
}

impl Keys {
    pub fn start(app: &AppHandle, sink: impl Fn(Event) + Send + Sync + 'static) -> Result<Keys, String> {
        let sink: Arc<dyn Fn(Event) + Send + Sync> = Arc::new(sink);
        let flags = Arc::new(Mutex::new(Flags::default()));
        let talk: Shortcut = TALK.parse().map_err(|e| format!("{e:?}"))?;
        let talk_id = talk.id();
        let (f, s) = (flags.clone(), sink.clone());
        app.plugin(
            tauri_plugin_global_shortcut::Builder::new()
                .with_handler(move |_app, shortcut, event| {
                    let pressed = event.state() == ShortcutState::Pressed;
                    if shortcut.id() != talk_id {
                        if pressed {
                            s(Event::Quick);
                        }
                        return;
                    }
                    let Ok(mut flags) = f.lock() else { return };
                    if pressed && !flags.talking && !flags.paused && flags.connected {
                        flags.talking = true;
                        drop(flags);
                        for e in [Emit::Arming, Emit::Prepare, Emit::Start] {
                            s(Event::Key(e, wall_ms()));
                        }
                    } else if !pressed && flags.talking {
                        flags.talking = false;
                        drop(flags);
                        s(Event::Key(Emit::End, wall_ms()));
                    }
                })
                .build(),
        )
        .map_err(|e| e.to_string())?;
        let taken = app.global_shortcut().register(talk).is_err();
        sink(Event::KeyTaken(taken));
        Ok(Keys { app: app.app_handle().clone(), flags, sink })
    }

    pub fn send(&self, command: Command) {
        match command {
            Command::Paused(paused) => {
                if let Ok(mut f) = self.flags.lock() {
                    f.paused = paused;
                }
            }
            Command::Connected(connected) => {
                if let Ok(mut f) = self.flags.lock() {
                    f.connected = connected;
                }
            }
            Command::Quick(combo) => {
                // Never hold the lock while the shortcut library works: its handler takes it.
                let old = self.flags.lock().ok().and_then(|mut f| f.quick.take());
                if let Some(old) = old {
                    let _ = self.app.global_shortcut().unregister(old);
                }
                let Some(shortcut) = combo.as_ref().and_then(accelerator).and_then(|a| a.parse::<Shortcut>().ok())
                else {
                    return;
                };
                let ok = self.app.global_shortcut().register(shortcut).is_ok();
                if ok {
                    if let Ok(mut f) = self.flags.lock() {
                        f.quick = Some(shortcut);
                    }
                }
                (self.sink)(Event::QuickTaken(!ok));
            }
            Command::Config(_) | Command::Live(_) => {}
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn writes_shortcuts_for_the_shortcut_library() {
        let combo = crate::link::parse_combo("Ctrl+Alt+K").unwrap();
        assert_eq!(accelerator(&combo).as_deref(), Some("Ctrl+Alt+K"));
        let combo = crate::link::parse_combo("Win+Shift+F12").unwrap();
        assert_eq!(accelerator(&combo).as_deref(), Some("Shift+Super+F12"));
        assert!(TALK.parse::<Shortcut>().is_ok());
    }
}
