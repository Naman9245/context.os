//! The shell's line to Kubo's server: the WebSocket /api/talk/shell (backend
//! api/talk.py). The shell says what the talk key does and what the tray
//! changes; it hears the key to watch, whether the orb should show, and what the
//! orb asked to open.

use std::time::Duration;

use futures_util::{SinkExt, StreamExt};
use serde::Deserialize;
use serde_json::{json, Value};
use tokio::sync::mpsc::UnboundedReceiver;
use tokio_tungstenite::tungstenite::Message;

use crate::keys::{self, Emit};

/// Windows' microphone privacy page: the one thing outside Kubo the orb may open.
pub const MIC_SETTINGS: &str = "ms-settings:privacy-microphone";

#[derive(Clone, Debug, PartialEq, Deserialize)]
#[serde(tag = "type", rename_all = "snake_case")]
pub enum FromServer {
    /// The talk settings (talk/prefs.py `for_shell`).
    Prefs(Prefs),
    /// How the turn stands: listening, thinking or speaking (`live`), and whether
    /// the orb should be on screen.
    State(TurnState),
    /// From Settings: start with Windows, put the orb back in its corner.
    Shell(ShellCommand),
    /// The orb was clicked (a page of the app) or a fix button (Windows' mic settings).
    Open(Open),
    Pong,
    #[serde(other)]
    Other,
}

#[derive(Clone, Debug, PartialEq, Deserialize)]
pub struct Prefs {
    pub key: String,
    pub hold_ms: u64,
    pub live_hold_ms: u64,
    pub show_ms: u64,
    pub prepare_ms: u64,
    #[serde(default)]
    pub modifier: bool,
    #[serde(default)]
    pub quick_key: String,
}

impl Prefs {
    /// The key to watch; None for a key this shell doesn't know.
    pub fn config(&self) -> Option<keys::Config> {
        Some(keys::Config {
            key: keys::key_code(&self.key)?,
            hold_ms: self.hold_ms,
            live_hold_ms: self.live_hold_ms,
            show_ms: self.show_ms,
            prepare_ms: self.prepare_ms,
            modifier: self.modifier,
        })
    }

    /// "Hold Space for 2 s to talk", for the tray.
    pub fn hint(&self) -> String {
        let key = match self.key.as_str() {
            "RightCtrl" => "Right Ctrl",
            "RightAlt" => "Right Alt",
            "RightShift" => "Right Shift",
            "CapsLock" => "Caps Lock",
            "ScrollLock" => "Scroll Lock",
            other => other,
        };
        match self.hold_ms {
            0..=249 => format!("Hold {key} to talk"),
            ms if ms % 1000 == 0 => format!("Hold {key} for {} s to talk", ms / 1000),
            ms => format!("Hold {key} for {:.1} s to talk", ms as f64 / 1000.0),
        }
    }
}

#[derive(Clone, Debug, PartialEq, Deserialize)]
pub struct TurnState {
    pub phase: String,
    pub live: bool,
    pub visible: bool,
    #[serde(default)]
    pub mic: String,
}

#[derive(Clone, Debug, Default, PartialEq, Deserialize)]
pub struct ShellCommand {
    pub autostart: Option<bool>,
    pub reset_orb: Option<bool>,
}

#[derive(Clone, Debug, Default, PartialEq, Deserialize)]
pub struct Open {
    pub path: Option<String>,
    pub uri: Option<String>,
}

/// What the key did, for the server.
pub fn key_message(emit: Emit, at: f64) -> Value {
    let phase = match emit {
        Emit::Arming => "arming",
        Emit::Prepare => "prepare",
        Emit::Start => "start",
        Emit::End => "end",
        Emit::Cancel => "cancel",
        Emit::Esc => return json!({"type": "esc"}),
    };
    json!({"type": "key", "phase": phase, "at": at})
}

/// A page of the app the orb may open: a path on Kubo's server, nothing else.
pub fn app_path(path: &str) -> Option<&str> {
    let fine = path.starts_with('/')
        && !path.starts_with("//")
        && path.len() <= 200
        && !path.chars().any(|c| c == '\\' || c.is_control());
    fine.then_some(path)
}

/// A key combination like "Ctrl+Alt+K", for quick type (talk/prefs.py `_COMBO`).
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Combo {
    pub ctrl: bool,
    pub alt: bool,
    pub shift: bool,
    pub win: bool,
    /// A Windows virtual-key code: A-Z, 0-9, Space or F1-F24.
    pub key: u32,
}

pub fn parse_combo(text: &str) -> Option<Combo> {
    let parts: Vec<&str> = text.split('+').map(str::trim).collect();
    let (key, modifiers) = parts.split_last()?;
    let mut combo = Combo::default();
    for m in modifiers {
        match *m {
            "Ctrl" => combo.ctrl = true,
            "Alt" => combo.alt = true,
            "Shift" => combo.shift = true,
            "Win" => combo.win = true,
            _ => return None,
        }
    }
    if !(combo.ctrl || combo.alt || combo.shift || combo.win) {
        return None; // a bare key isn't a shortcut
    }
    combo.key = match *key {
        "Space" => keys::vk::SPACE,
        k if k.len() == 1 && k.chars().all(|c| c.is_ascii_uppercase() || c.is_ascii_digit()) => k.as_bytes()[0] as u32,
        k if k.starts_with('F') => {
            let n: u32 = k[1..].parse().ok()?;
            if !(1..=24).contains(&n) {
                return None;
            }
            keys::vk::F1 + n - 1
        }
        _ => return None,
    };
    Some(combo)
}

/// Keeps the line to the server open: connects, says hello, passes on what each
/// side says, pings, and connects again when the server goes away. Returns when the
/// shell stops (the outgoing queue closes).
pub async fn run(
    url: String,
    mut outgoing: UnboundedReceiver<Value>,
    hello: impl Fn() -> Value,
    on_message: impl Fn(FromServer),
    on_connection: impl Fn(bool),
) {
    let mut wait = Duration::from_millis(250);
    loop {
        // What was said while there was no server is out of date now.
        loop {
            match outgoing.try_recv() {
                Ok(_) => continue,
                Err(tokio::sync::mpsc::error::TryRecvError::Empty) => break,
                Err(tokio::sync::mpsc::error::TryRecvError::Disconnected) => return,
            }
        }
        // No Nagle: a key press goes out at once.
        if let Ok((ws, _)) = tokio_tungstenite::connect_async_with_config(url.as_str(), None, true).await {
            let (mut sink, mut stream) = ws.split();
            if sink.send(Message::text(hello().to_string())).await.is_ok() {
                wait = Duration::from_millis(250);
                on_connection(true);
                let mut ping = tokio::time::interval(Duration::from_secs(20));
                ping.tick().await;
                loop {
                    tokio::select! {
                        incoming = stream.next() => match incoming {
                            Some(Ok(Message::Text(text))) => {
                                if let Ok(message) = serde_json::from_str::<FromServer>(text.as_str()) {
                                    on_message(message);
                                }
                            }
                            Some(Ok(Message::Close(_))) | Some(Err(_)) | None => break,
                            Some(Ok(_)) => {}
                        },
                        out = outgoing.recv() => match out {
                            Some(message) => {
                                if sink.send(Message::text(message.to_string())).await.is_err() {
                                    break;
                                }
                            }
                            None => {
                                let _ = sink.close().await;
                                on_connection(false);
                                return;
                            }
                        },
                        _ = ping.tick() => {
                            if sink.send(Message::text(json!({"type": "ping"}).to_string())).await.is_err() {
                                break;
                            }
                        }
                    }
                }
                on_connection(false);
            }
        }
        tokio::time::sleep(wait).await;
        wait = (wait * 2).min(Duration::from_secs(5));
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn parse(text: &str) -> FromServer {
        serde_json::from_str(text).unwrap()
    }

    #[test]
    fn reads_the_servers_talk_settings() {
        let m = parse(
            r#"{"type":"prefs","key":"Space","hold_ms":2000,"live_hold_ms":300,"show_ms":500,
                "prepare_ms":1700,"mode":"hold","modifier":false,"quick_key":"Ctrl+Alt+K"}"#,
        );
        let FromServer::Prefs(prefs) = m else { panic!("not prefs: {m:?}") };
        assert_eq!(prefs.config(), Some(keys::Config::default()));
        assert_eq!(prefs.quick_key, "Ctrl+Alt+K");
        assert_eq!(prefs.hint(), "Hold Space for 2 s to talk");
        let right_ctrl = Prefs { key: "RightCtrl".into(), hold_ms: 0, modifier: true, ..prefs.clone() };
        assert_eq!(right_ctrl.config().unwrap().key, keys::vk::RCONTROL);
        assert_eq!(right_ctrl.hint(), "Hold Right Ctrl to talk");
        assert_eq!(Prefs { hold_ms: 1500, ..prefs.clone() }.hint(), "Hold Space for 1.5 s to talk");
        assert_eq!(Prefs { key: "Enter".into(), ..prefs }.config(), None);
    }

    #[test]
    fn reads_the_rest_and_skips_what_it_doesnt_know() {
        assert_eq!(
            parse(r#"{"type":"state","phase":"listening","live":true,"visible":true,"mic":"open"}"#),
            FromServer::State(TurnState { phase: "listening".into(), live: true, visible: true, mic: "open".into() })
        );
        assert_eq!(
            parse(r#"{"type":"shell","reset_orb":true}"#),
            FromServer::Shell(ShellCommand { autostart: None, reset_orb: Some(true) })
        );
        assert_eq!(
            parse(r#"{"type":"open","uri":"ms-settings:privacy-microphone"}"#),
            FromServer::Open(Open { path: None, uri: Some(MIC_SETTINGS.into()) })
        );
        assert_eq!(parse(r#"{"type":"pong"}"#), FromServer::Pong);
        assert_eq!(parse(r#"{"type":"something_new","x":1}"#), FromServer::Other);
    }

    #[test]
    fn tells_the_server_what_the_key_did() {
        assert_eq!(key_message(Emit::Start, 12.5), json!({"type": "key", "phase": "start", "at": 12.5}));
        assert_eq!(key_message(Emit::Cancel, 1.0)["phase"], "cancel");
        assert_eq!(key_message(Emit::Esc, 1.0), json!({"type": "esc"}));
    }

    #[test]
    fn opens_only_pages_of_the_app() {
        assert_eq!(app_path("/chat"), Some("/chat"));
        assert_eq!(app_path("/settings#talk"), Some("/settings#talk"));
        assert_eq!(app_path("//evil.example/x"), None);
        assert_eq!(app_path("https://evil.example"), None);
        assert_eq!(app_path("/a\\b"), None);
        assert_eq!(app_path("/a\nb"), None);
    }

    #[test]
    fn reads_shortcuts_like_settings_writes_them() {
        assert_eq!(parse_combo("Ctrl+Alt+K"), Some(Combo { ctrl: true, alt: true, key: 0x4B, ..Combo::default() }));
        assert_eq!(parse_combo("Win+Shift+Space").map(|c| (c.win, c.shift, c.key)), Some((true, true, 0x20)));
        assert_eq!(parse_combo("Ctrl+F12").map(|c| c.key), Some(0x7B));
        assert_eq!(parse_combo("Ctrl+7").map(|c| c.key), Some(0x37));
        assert_eq!(parse_combo("K"), None);
        assert_eq!(parse_combo("Ctrl+F25"), None);
        assert_eq!(parse_combo("Hyper+K"), None);
        assert_eq!(parse_combo(""), None);
    }
}
