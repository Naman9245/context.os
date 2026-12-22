//! The shell's own few settings, in shell.json in the shell's config folder: where
//! the orb was left, and the tray's Mic and Pause (so they hold after a restart).
//! Everything else (the key, the voice...) is the server's.

use std::fs;
use std::io;
use std::path::Path;

use serde::{Deserialize, Serialize};

#[derive(Clone, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(default)]
pub struct Store {
    /// The orb's bottom-right corner in screen pixels, once the student moved it.
    pub orb_corner: Option<(i32, i32)>,
    /// Tray: "Microphone on" unticked.
    pub mic_off: bool,
    /// Tray: "Pause Kubo" ticked.
    pub paused: bool,
    /// Start with Windows was switched on at the first start (the student may turn
    /// it off again, and it then stays off).
    pub autostart_offered: bool,
}

impl Store {
    /// The saved settings; the defaults when there are none or they can't be read.
    pub fn load(path: &Path) -> Store {
        fs::read_to_string(path).ok().and_then(|text| serde_json::from_str(&text).ok()).unwrap_or_default()
    }

    /// Writes through a temporary file, so a crash never leaves half a file.
    pub fn save(&self, path: &Path) -> io::Result<()> {
        if let Some(dir) = path.parent() {
            fs::create_dir_all(dir)?;
        }
        let text = serde_json::to_string_pretty(self).map_err(io::Error::other)?;
        let partial = path.with_extension("json.partial");
        fs::write(&partial, text)?;
        fs::rename(&partial, path)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::path::PathBuf;

    fn temp(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("kubo-store-{}-{name}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        dir.join("shell.json")
    }

    #[test]
    fn saves_and_loads() {
        let path = temp("round");
        let store = Store { orb_corner: Some((1900, 1030)), mic_off: true, paused: false, autostart_offered: true };
        store.save(&path).unwrap();
        assert_eq!(Store::load(&path), store);
        let _ = fs::remove_dir_all(path.parent().unwrap());
    }

    #[test]
    fn missing_or_broken_files_give_the_defaults() {
        let path = temp("broken");
        assert_eq!(Store::load(&path), Store::default());
        fs::create_dir_all(path.parent().unwrap()).unwrap();
        fs::write(&path, "{not json").unwrap();
        assert_eq!(Store::load(&path), Store::default());
        // An older file without the newer fields still loads.
        fs::write(&path, r#"{"mic_off": true}"#).unwrap();
        assert!(Store::load(&path).mic_off);
        let _ = fs::remove_dir_all(path.parent().unwrap());
    }
}
