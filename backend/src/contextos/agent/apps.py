"""The apps and websites Kubo knows how to open, and how to search the web.

This is the allowlist: Kubo can only launch an app listed here. It is looked for
the way the student would find it: a program on PATH, one Windows has registered,
its Start menu shortcut, or its Microsoft Store entry. Anything not installed falls
back to its web version when it has one.
"""

from __future__ import annotations

import difflib
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, quote_plus


@dataclass(frozen=True)
class App:
    key: str
    name: str
    aliases: tuple[str, ...]
    # Executables to try, in order. Windows names end in .exe so they never match
    # a Linux program (plain `calc` there is a console calculator with no window).
    commands: tuple[str, ...] = ()
    web: str | None = None     # used when the app is not installed
    # Its shortcut's name in Windows' Start menu. Most apps that install for one user
    # (Discord, Telegram, Postman) are on neither PATH nor in the registry.
    start_menu: tuple[str, ...] = ()
    store: str | None = None   # its id in the Microsoft Store: "package family!app"
    heard: bool = False        # Kubo's ears are told this name (voice/hints.py)


OFFICE = "https://www.office.com/launch"

APPS = [
    App("spotify", "Spotify", ("spotify",), ("spotify",), "https://open.spotify.com",
        ("Spotify",), "SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify", heard=True),
    App("discord", "Discord", ("discord",), ("discord",), "https://discord.com/app",
        ("Discord",), heard=True),
    App("chrome", "Google Chrome", ("chrome", "google chrome", "browser", "the browser"),
        ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome.exe"),
        heard=True),
    App("firefox", "Firefox", ("firefox", "mozilla"), ("firefox", "firefox.exe"), heard=True),
    App("vscode", "VS Code", ("vs code", "vscode", "visual studio code", "visual studio",
                              "code editor"),
        ("code",), "https://vscode.dev", ("Visual Studio Code",), heard=True),
    App("files", "Files", ("files", "file manager", "nautilus", "file explorer", "explorer"),
        ("nautilus", "dolphin", "thunar", "nemo", "explorer.exe"), heard=True),
    App("calculator", "Calculator", ("calculator", "calc"),
        ("gnome-calculator", "kcalc", "galculator", "calc.exe"), heard=True),
    App("terminal", "Terminal", ("terminal", "windows terminal", "command prompt", "cmd",
                                 "powershell"),
        ("gnome-terminal", "konsole", "xfce4-terminal", "x-terminal-emulator", "wt.exe"),
        heard=True),
    App("telegram", "Telegram", ("telegram",), ("telegram-desktop", "telegram"),
        "https://web.telegram.org", ("Telegram", "Telegram Desktop"), heard=True),
    App("whatsapp", "WhatsApp", ("whatsapp", "whats app", "whatsapp desktop",
                                 "whats"),  # "what's app", when "app" is dropped
        (), "https://web.whatsapp.com", ("WhatsApp",),
        "5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App", heard=True),
    App("zoom", "Zoom", ("zoom",), ("zoom",), "https://app.zoom.us/wc",
        ("Zoom Workplace", "Zoom"), heard=True),
    App("slack", "Slack", ("slack",), ("slack",), "https://app.slack.com", ("Slack",), heard=True),

    # Browsers and study
    App("brave", "Brave", ("brave", "brave browser"), ("brave-browser", "brave.exe"),
        start_menu=("Brave",)),
    App("edge", "Microsoft Edge", ("edge", "microsoft edge", "ms edge"),
        ("microsoft-edge", "msedge.exe")),
    App("word", "Word", ("word", "ms word", "microsoft word"), ("winword.exe",),
        f"{OFFICE}/word", ("Word",)),
    App("excel", "Excel", ("excel", "ms excel", "microsoft excel"), ("excel.exe",),
        f"{OFFICE}/excel", ("Excel",)),
    App("powerpoint", "PowerPoint", ("powerpoint", "power point", "ppt", "ms powerpoint",
                                     "microsoft powerpoint"),
        ("powerpnt.exe",), f"{OFFICE}/powerpoint", ("PowerPoint",)),
    App("onenote", "OneNote", ("onenote", "one note"), ("onenote.exe",),
        "https://www.onenote.com/notebooks", ("OneNote",),
        "Microsoft.Office.OneNote_8wekyb3d8bbwe!microsoft.onenoteim"),
    App("outlook", "Outlook", ("outlook", "microsoft outlook"), ("outlook.exe",),
        "https://outlook.live.com", ("Outlook",),
        "Microsoft.OutlookForWindows_8wekyb3d8bbwe!Microsoft.OutlookforWindows"),
    App("teams", "Microsoft Teams", ("teams", "ms teams", "microsoft teams"),
        ("ms-teams.exe",), "https://teams.microsoft.com", ("Microsoft Teams",),
        "MSTeams_8wekyb3d8bbwe!MSTeams"),
    App("notion", "Notion", ("notion",), (), "https://www.notion.so", ("Notion",)),
    App("obsidian", "Obsidian", ("obsidian",), ("obsidian",), start_menu=("Obsidian",)),

    # Coding and design
    App("cursor", "Cursor", ("cursor",), (), start_menu=("Cursor",)),
    App("androidstudio", "Android Studio", ("android studio",), (),
        start_menu=("Android Studio",)),
    App("pycharm", "PyCharm", ("pycharm", "py charm"), ("pycharm",), start_menu=("PyCharm",)),
    App("intellij", "IntelliJ IDEA", ("intellij", "intellij idea"), (),
        start_menu=("IntelliJ IDEA",)),
    App("eclipse", "Eclipse", ("eclipse",), ("eclipse",),
        start_menu=("Eclipse IDE", "Eclipse")),
    App("jupyter", "Jupyter Notebook", ("jupyter", "jupyter notebook"), (),
        start_menu=("Jupyter Notebook",)),
    App("anaconda", "Anaconda Navigator", ("anaconda", "anaconda navigator"), (),
        start_menu=("Anaconda Navigator",)),
    App("spyder", "Spyder", ("spyder",), (), start_menu=("Spyder",)),
    App("matlab", "MATLAB", ("matlab",), ("matlab.exe",), "https://matlab.mathworks.com",
        ("MATLAB",)),
    App("arduino", "Arduino IDE", ("arduino", "arduino ide"), (), start_menu=("Arduino IDE",)),
    App("postman", "Postman", ("postman",), ("postman",), "https://web.postman.co",
        ("Postman",)),
    App("docker", "Docker Desktop", ("docker", "docker desktop"), (),
        start_menu=("Docker Desktop",)),
    App("gitbash", "Git Bash", ("git bash",), (), start_menu=("Git Bash",)),
    App("githubdesktop", "GitHub Desktop", ("github desktop",), (),
        start_menu=("GitHub Desktop",)),
    App("figma", "Figma", ("figma",), (), "https://www.figma.com", ("Figma",)),

    # Play, and what comes with Windows
    App("steam", "Steam", ("steam",), ("steam",), "https://store.steampowered.com", ("Steam",)),
    App("vlc", "VLC", ("vlc", "vlc player", "vlc media player"), ("vlc", "vlc.exe"),
        start_menu=("VLC media player",)),
    App("obs", "OBS Studio", ("obs", "obs studio"), ("obs",), start_menu=("OBS Studio",)),
    App("notepad", "Notepad", ("notepad", "note pad"),
        ("gnome-text-editor", "gedit", "notepad.exe")),
    App("paint", "Paint", ("paint", "ms paint"), ("mspaint.exe",)),
    App("snippingtool", "Snipping Tool", ("snipping tool", "snip", "screenshot tool"),
        ("snippingtool.exe",), store="Microsoft.ScreenSketch_8wekyb3d8bbwe!App"),
    App("camera", "Camera", ("camera", "webcam"), (),
        store="Microsoft.WindowsCamera_8wekyb3d8bbwe!App"),
    App("clock", "Clock", ("clock", "alarm", "alarms", "timer", "stopwatch"), (),
        store="Microsoft.WindowsAlarms_8wekyb3d8bbwe!App"),
    App("photos", "Photos", ("photos", "gallery"), (), "https://photos.google.com",
        store="Microsoft.Windows.Photos_8wekyb3d8bbwe!App"),
    App("stickynotes", "Sticky Notes", ("sticky notes", "sticky note"), (),
        store="Microsoft.MicrosoftStickyNotes_8wekyb3d8bbwe!App"),
    App("settings", "Windows Settings", ("settings", "windows settings", "system settings"),
        ("gnome-control-center",), store="windows.immersivecontrolpanel_cw5n1h2txyewy!"
                                         "microsoft.windows.immersivecontrolpanel"),
    App("msstore", "Microsoft Store", ("microsoft store", "app store"), (),
        store="Microsoft.WindowsStore_8wekyb3d8bbwe!App"),
]

SITES = {
    "youtube": "https://www.youtube.com",
    "yt": "https://www.youtube.com",
    "wikipedia": "https://www.wikipedia.org",
    "wiki": "https://www.wikipedia.org",
    "google": "https://www.google.com",
    "gmail": "https://mail.google.com",
    "mail": "https://mail.google.com",
    "google drive": "https://drive.google.com",
    "drive": "https://drive.google.com",
    "google classroom": "https://classroom.google.com",
    "classroom": "https://classroom.google.com",
    "google maps": "https://maps.google.com",
    "maps": "https://maps.google.com",
    "calendar": "https://calendar.google.com",
    "google calendar": "https://calendar.google.com",
    "github": "https://github.com",
    "chatgpt": "https://chatgpt.com",
    "claude": "https://claude.ai",
    "gemini": "https://gemini.google.com",
    "linkedin": "https://www.linkedin.com",
    "instagram": "https://www.instagram.com",
    "twitter": "https://x.com",
    "x": "https://x.com",
    "reddit": "https://www.reddit.com",
    "netflix": "https://www.netflix.com",
    "amazon": "https://www.amazon.in",
    "stack overflow": "https://stackoverflow.com",
    "stackoverflow": "https://stackoverflow.com",
    "leetcode": "https://leetcode.com",
    "geeksforgeeks": "https://www.geeksforgeeks.org",
    "gfg": "https://www.geeksforgeeks.org",
    "canva": "https://www.canva.com",
    "google docs": "https://docs.google.com",
    "google sheets": "https://sheets.google.com",
    "google slides": "https://slides.google.com",
    "google meet": "https://meet.google.com",
    "youtube music": "https://music.youtube.com",
}

ENGINES = {
    "google": ("Google", lambda q: f"https://www.google.com/search?q={quote_plus(q)}"),
    # Special:Search jumps straight to the article when the title matches.
    "wikipedia": ("Wikipedia",
                  lambda q: f"https://en.wikipedia.org/wiki/Special:Search?search={quote_plus(q)}"),
    "youtube": ("YouTube",
                lambda q: f"https://www.youtube.com/results?search_query={quote_plus(q)}"),
    "spotify": ("Spotify", lambda q: f"https://open.spotify.com/search/{quote(q)}"),
    "maps": ("Google Maps", lambda q: f"https://www.google.com/maps/search/{quote_plus(q)}"),
    "github": ("GitHub", lambda q: f"https://github.com/search?q={quote_plus(q)}"),
}
ENGINE_ALIASES = {
    "google": "google", "wikipedia": "wikipedia", "wiki": "wikipedia", "youtube": "youtube",
    "yt": "youtube", "spotify": "spotify", "maps": "maps", "google maps": "maps",
    "github": "github",
}


def _key(name: str) -> str:
    return re.sub(r"['’]", "", name).strip().lower()  # "what's app" is "whats app"


def find_app(name: str) -> App | None:
    key = _key(name)
    for app in APPS:
        if key == app.key or key in app.aliases:
            return app
    return None


# Names long enough that a near miss is not another word ("zoom" and "room").
_LONG_NAMES = {alias: app for app in APPS for alias in app.aliases if len(alias) >= 5}


def closest_app(name: str) -> App | None:
    """The app a misheard name means: "views code" -> VS Code, "discard" -> Discord.
    Ask only when nothing else has that name."""
    close = difflib.get_close_matches(_key(name), list(_LONG_NAMES), n=1, cutoff=0.82)
    return _LONG_NAMES[close[0]] if close else None


def installed_command(app: App) -> str | None:
    for cmd in app.commands:
        path = shutil.which(cmd)
        if not path and cmd.endswith(".exe"):
            path = _app_path(cmd)
        if path:
            return path
    return None


# Where Windows installers register their programs. Chrome and Firefox install
# outside PATH, so this is the only way to find them there.
APP_PATHS = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"


def _app_path(exe: str) -> str | None:
    """Where Windows' App Paths registry says `exe` is - per-user installs first."""
    try:
        import winreg
    except ImportError:  # not Windows
        return None
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            value = winreg.QueryValue(hive, rf"{APP_PATHS}\{exe}")
        except OSError:
            continue
        path = os.path.expandvars(value.strip('"'))  # some installers quote it
        # A missing file was left behind by an uninstall. Store apps point into the
        # locked WindowsApps folder; they start through their alias on PATH instead.
        if os.path.isfile(path) and "windowsapps" not in (p.lower() for p in Path(path).parts):
            return path
    return None


def installed_shortcut(app: App) -> str | None:
    """What the system can open to start an app that `installed_command` can't find: its
    Start menu shortcut, or its Store entry. Names come from APPS, never from the chat."""
    if app.start_menu:
        shortcuts = _start_menu()
        for name in app.start_menu:
            found = _shortcut(name, shortcuts)
            if found:
                return found
    if app.store and _in_store(app.store):
        return rf"shell:AppsFolder\{app.store}"
    return None


# "PyCharm Community Edition 2026.1", "MATLAB R2026a": the same app with its version.
_EDITION = re.compile(r"(?: (?:\S*\d\S*|community|professional|ultimate|education(?:al)?|"
                      r"edition|for|java|enterprise|developers|-))+", re.I)


def _shortcut(name: str, shortcuts: dict[str, str]) -> str | None:
    if name.lower() in shortcuts:
        return shortcuts[name.lower()]
    versions = [s for s in shortcuts
                if s.startswith(name.lower() + " ") and _EDITION.fullmatch(s[len(name):])]
    return shortcuts[max(versions)] if versions else None  # the newest one


def _start_menu() -> dict[str, str]:
    """The shortcuts in Windows' Start menu, by name: the student's own, then everyone's."""
    out: dict[str, str] = {}
    for base in ("APPDATA", "PROGRAMDATA"):
        root = os.environ.get(base)
        if os.name == "nt" and root:
            folder = Path(root) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
            for link in sorted(folder.rglob("*.lnk"), key=lambda p: len(p.parts)):
                out.setdefault(link.stem.lower(), str(link))
    return out


def _in_store(app_id: str) -> bool:
    """Whether this Store app is installed: Windows keeps a folder for each one."""
    root = os.environ.get("LOCALAPPDATA")
    return os.name == "nt" and bool(root) and \
        (Path(root) / "Packages" / app_id.split("!")[0]).is_dir()


def find_site(name: str) -> str | None:
    name = name.strip().lower()
    if name in SITES:
        return SITES[name]
    # "geeksforgeeks.org", "moodle.mycollege.edu" - anything that looks like a domain.
    if re.fullmatch(r"(https?://)?[a-z0-9-]+(\.[a-z0-9-]+)+(/\S*)?", name):
        return name if name.startswith("http") else f"https://{name}"
    return None


def search_url(engine: str, query: str) -> tuple[str, str]:
    """(label, url) for searching `query` on `engine` (default Google)."""
    label, build = ENGINES[ENGINE_ALIASES.get(engine.lower(), "google")]
    return label, build(query)
