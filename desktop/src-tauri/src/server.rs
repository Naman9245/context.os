//! Kubo's server, kept running (F2.1). The shell uses the server already running
//! on this laptop (started with `contextos serve`, or by an earlier shell); if none
//! answers, it starts its own from backend/.venv with no console window, and starts
//! it again within 2 s if it stops. A server that keeps stopping is waited for
//! longer each time, and the student is told where its output is.

use std::fs::File;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use tokio::io::{AsyncReadExt, AsyncWriteExt};
use tokio::net::TcpStream;
use tokio::sync::Notify;
use tokio::time::{sleep, timeout};

/// Where Kubo's server listens (the Chrome extension knows this port too).
pub const ADDRESS: &str = "127.0.0.1:8000";

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Backend {
    /// backend/, where `.env` is read from.
    pub dir: PathBuf,
    pub python: PathBuf,
}

/// The venv's Python: pythonw on Windows, so no console window ever shows.
fn python_in(dir: &Path) -> PathBuf {
    if cfg!(windows) {
        dir.join(".venv").join("Scripts").join("pythonw.exe")
    } else {
        dir.join(".venv").join("bin").join("python")
    }
}

/// The backend to start: `KUBO_BACKEND` if set, else the repo's backend/ found by
/// walking up from the shell's own program (desktop/src-tauri/target/... in a checkout).
pub fn find_backend(chosen: Option<PathBuf>, from: &Path) -> Option<Backend> {
    let found = |dir: PathBuf| {
        let python = python_in(&dir);
        python.is_file().then_some(Backend { dir, python })
    };
    if let Some(dir) = chosen {
        return found(dir);
    }
    from.ancestors().find_map(|dir| found(dir.join("backend")))
}

pub fn spawn(backend: &Backend, output: Option<&Path>) -> std::io::Result<Child> {
    let mut command = Command::new(&backend.python);
    command.args(["-m", "contextos.cli", "serve"]).current_dir(&backend.dir).stdin(Stdio::null());
    // What the server prints before its own log file is open (an import error,
    // the port taken) goes to a file the student can be pointed at.
    match output.and_then(|path| File::create(path).ok()) {
        Some(file) => {
            let copy = file.try_clone()?;
            command.stdout(file).stderr(copy);
        }
        None => {
            command.stdout(Stdio::null()).stderr(Stdio::null());
        }
    }
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        command.creation_flags(CREATE_NO_WINDOW);
    }
    command.spawn()
}

/// Whether Kubo's server answers /api/health (one plain HTTP request, so no
/// HTTP client is needed).
pub async fn healthy(address: &str) -> bool {
    let Ok(Ok(mut stream)) = timeout(Duration::from_millis(1500), TcpStream::connect(address)).await else {
        return false;
    };
    let request = format!("GET /api/health HTTP/1.1\r\nHost: {address}\r\nConnection: close\r\n\r\n");
    if stream.write_all(request.as_bytes()).await.is_err() {
        return false;
    }
    let mut head = [0u8; 16];
    matches!(timeout(Duration::from_secs(3), stream.read(&mut head)).await, Ok(Ok(n)) if status_ok(&head[..n]))
}

pub fn status_ok(head: &[u8]) -> bool {
    head.starts_with(b"HTTP/1.1 200") || head.starts_with(b"HTTP/1.0 200")
}

/// How long to wait before starting the server again, after `failures` quick
/// failures in a row: at once the first time (the 2 s promise), then longer.
pub fn backoff(failures: u32) -> Duration {
    Duration::from_millis(match failures {
        0 | 1 => 0,
        2 => 1000,
        3 => 2000,
        4 => 5000,
        5 => 10_000,
        _ => 30_000,
    })
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Event {
    /// Starting our own server.
    Starting,
    /// It answers; `ours` when this shell started it (and stops it on Quit).
    Up { ours: bool },
    /// It stopped answering. `problem` says what the student can do, when they must.
    Down { problem: Option<String> },
}

/// A server that stops within this long of starting counts as a quick failure.
const QUICK: Duration = Duration::from_secs(30);

pub struct Supervisor {
    pub address: String,
    pub backend: Option<Backend>,
    /// Never start a server, only use one (KUBO_ATTACH=1: debug runs next to
    /// scripts/e2e_server.py, so nothing touches the real ~/.contextos).
    pub attach_only: bool,
    /// The server this shell started, so Quit can stop it.
    pub child: Arc<Mutex<Option<Child>>>,
    /// The shell's line to the server dropped: check on the server now.
    pub lost: Arc<Notify>,
    /// Where our server's early output goes.
    pub output: Option<PathBuf>,
}

impl Supervisor {
    pub async fn run(self, report: impl Fn(Event)) {
        let mut failures = 0u32;
        loop {
            if healthy(&self.address).await {
                let ours = self.child.lock().map(|c| c.is_some()).unwrap_or(false);
                report(Event::Up { ours });
                let since = Instant::now();
                self.wait_while_up().await;
                if !ours {
                    // Someone else's server (a terminal's --reload restarts it): give it
                    // a moment before starting another.
                    for _ in 0..6 {
                        sleep(Duration::from_millis(500)).await;
                        if healthy(&self.address).await {
                            break;
                        }
                    }
                    if healthy(&self.address).await {
                        continue;
                    }
                }
                failures = if ours && since.elapsed() < QUICK { failures + 1 } else { 0 };
                report(Event::Down { problem: None });
                sleep(backoff(failures)).await;
                continue;
            }
            let Some(backend) = self.backend.as_ref().filter(|_| !self.attach_only) else {
                let problem = if self.attach_only {
                    "Waiting for Kubo's server on 127.0.0.1:8000 (this shell only attaches).".to_string()
                } else {
                    "Kubo's server isn't running, and this app can't find it to start it. \
                     Start it with `contextos serve` in the backend folder."
                        .to_string()
                };
                report(Event::Down { problem: Some(problem) });
                sleep(Duration::from_secs(2)).await;
                continue;
            };
            report(Event::Starting);
            let started = Instant::now();
            match spawn(backend, self.output.as_deref()) {
                Ok(child) => *self.child.lock().unwrap() = Some(child),
                Err(e) => {
                    failures += 1;
                    report(Event::Down { problem: Some(format!("Kubo couldn't start its server: {e}.")) });
                    sleep(backoff(failures).max(Duration::from_secs(2))).await;
                    continue;
                }
            }
            if self.wait_for_health().await {
                continue; // Up, at the top of the loop.
            }
            self.stop();
            failures = if started.elapsed() < QUICK * 3 { failures + 1 } else { 1 };
            let output = self.output.as_ref().map(|p| p.display().to_string()).unwrap_or_default();
            let problem = (failures >= 2)
                .then(|| format!("Kubo's server keeps stopping as it starts. What it said is in {output}."));
            report(Event::Down { problem });
            sleep(backoff(failures)).await;
        }
    }

    /// Returns when the server seems gone: our own stopped, or the line dropped
    /// and the server doesn't answer.
    async fn wait_while_up(&self) {
        loop {
            tokio::select! {
                _ = self.lost.notified() => {
                    if !healthy(&self.address).await {
                        self.reap();
                        return;
                    }
                }
                _ = sleep(Duration::from_millis(500)) => {
                    if self.exited() {
                        self.reap();
                        return;
                    }
                }
            }
        }
    }

    /// Up to 90 s for a starting server to answer (the first start after an
    /// update runs migrations); false if it stopped instead.
    async fn wait_for_health(&self) -> bool {
        let deadline = Instant::now() + Duration::from_secs(90);
        while Instant::now() < deadline {
            sleep(Duration::from_millis(250)).await;
            if self.exited() {
                self.reap();
                return false;
            }
            if healthy(&self.address).await {
                return true;
            }
        }
        false
    }

    fn exited(&self) -> bool {
        match self.child.lock().unwrap().as_mut() {
            Some(child) => !matches!(child.try_wait(), Ok(None)),
            None => false,
        }
    }

    fn reap(&self) {
        if let Some(mut child) = self.child.lock().unwrap().take() {
            let _ = child.kill();
            let _ = child.wait();
        }
    }

    pub fn stop(&self) {
        self.reap();
    }
}

/// Stops the server this shell started (Quit). One started by hand keeps running.
pub fn stop_ours(child: &Mutex<Option<Child>>) {
    if let Some(mut child) = child.lock().ok().and_then(|mut c| c.take()) {
        let _ = child.kill();
        let _ = child.wait();
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn finds_the_backend_above_the_program() {
        let root = std::env::temp_dir().join(format!("kubo-find-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        let python = python_in(&root.join("backend"));
        std::fs::create_dir_all(python.parent().unwrap()).unwrap();
        std::fs::write(&python, b"").unwrap();
        let exe_dir = root.join("desktop").join("src-tauri").join("target").join("debug");
        std::fs::create_dir_all(&exe_dir).unwrap();

        let found = find_backend(None, &exe_dir).unwrap();
        assert_eq!(found.dir, root.join("backend"));
        assert_eq!(found.python, python);
        assert_eq!(find_backend(Some(root.join("backend")), Path::new("/")), Some(found));
        assert_eq!(find_backend(Some(root.join("nowhere")), &exe_dir), None);
        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn reads_the_health_answer() {
        assert!(status_ok(b"HTTP/1.1 200 OK\r\n"));
        assert!(!status_ok(b"HTTP/1.1 503 Service Unavailable"));
        assert!(!status_ok(b""));
    }

    #[test]
    fn starts_again_at_once_then_waits_longer() {
        assert_eq!(backoff(1), Duration::ZERO);
        assert!(backoff(2) <= Duration::from_secs(2));
        assert!(backoff(4) > backoff(3));
        assert_eq!(backoff(99), Duration::from_secs(30));
    }

    #[tokio::test]
    async fn nothing_listening_is_not_healthy() {
        // A port nothing listens on (bound, then dropped).
        let port = std::net::TcpListener::bind("127.0.0.1:0").unwrap().local_addr().unwrap().port();
        assert!(!healthy(&format!("127.0.0.1:{port}")).await);
    }

    #[tokio::test]
    async fn a_server_answering_200_is_healthy() {
        let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
        let address = listener.local_addr().unwrap().to_string();
        tokio::spawn(async move {
            let (mut socket, _) = listener.accept().await.unwrap();
            let mut buf = [0u8; 256];
            let _ = socket.read(&mut buf).await;
            let _ = socket.write_all(b"HTTP/1.1 200 OK\r\ncontent-length: 2\r\n\r\n{}").await;
        });
        assert!(healthy(&address).await);
    }
}
