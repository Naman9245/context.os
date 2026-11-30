# F7. Ship it to every student

| | |
|---|---|
| Status | proposed, 30 November 2026 |
| Size | M to L (two to four weeks of part-time work) |
| Needs | F2 (the desktop shell); best after F4 |
| Takes over | PLAN.md phase 09 (packaging) |
| Index | [All PRDs](README.md) |

## Summary

Any student installs Kubo in a few minutes on an ordinary laptop, without
Python, Node or a terminal. The first run sets everything up by talking. Kubo
updates only when the student says so, never loses their data, and works for
free.

## Why

Today ContextOS runs from a terminal after installing Python and Node, editing a
`.env` file and building the frontend. That is fine for its developer and
impossible for most students. "Used by so many people" starts here.

## Goals

1. From download to Kubo's first spoken reply in under 5 minutes.
2. Works on an ordinary laptop: 8 GB of RAM, 4 cores, no graphics card.
3. Free to run: every feature that can work without an AI key does.
4. Safe updates that keep everything and can be rolled back.
5. When something breaks, the student can report it in one click, without
   sharing anything private.

## Not in this phase

App stores, accounts, a shared cloud service, phones. Each would need its own
PRD.

## Stories

- A student downloads one installer from the project's releases page and runs
  it. No admin password, no terminal.
- Kubo says hello and sets up by talking: your name; which folders to watch
  (Downloads suggested); your subjects (read from a syllabus PDF, or said
  aloud); three voices to choose from; press the key you want and test it; a mic
  test; an optional AI key with a two-minute guide; one screen on privacy.
- A month later the tray says a new version is ready, with what is new. One
  click installs it; everything is still there.
- Something goes wrong. "Report a problem" shows exactly what would be sent (no
  file names, no chat, no audio, no keys) and opens it as a GitHub issue or an
  email only after the student reads it.

## Requirements

**F7.1 (P0) The Windows installer.** One file, installed per user without admin
rights: the desktop shell (F2), the backend frozen with PyInstaller (PLAN.md
09), and the interface. Voice and ML models are not bundled; they download on
first use with consent (F1.10). A Start menu entry, and start-with-Windows as a
first-run choice.

**F7.2 (P0) First run, by talking.** The setup in the stories above, done in
under 5 minutes, every step skippable and changeable later in Settings.

**F7.3 (P0) Fits the laptop.** The first run checks RAM, CPU and free disk, picks
model sizes that meet the speed targets (F1.12), and says plainly when the
laptop is below the minimum.

**F7.4 (P0) Updates.** Kubo checks the project's GitHub releases (daily, or only
when asked, as a setting), shows what is new, installs only after the student
agrees, keeps all data and settings, and can roll back to the previous version.
Never installs by itself (PLAN.md 09).

**F7.5 (P0) Problem reports.** Opt-in crash reports, or "Copy report" by hand.
A report carries the version, the error id (F0.2), the log lines around it and
timings, scrubbed of file names, file contents, chat text, audio and keys. The
student sees it before it goes anywhere.

**F7.6 (P0) Signed builds.** Installers signed with a code-signing certificate,
so Windows SmartScreen and antivirus software do not block them or scare
students away.

**F7.7 (P0) Licences and privacy, reviewed.** A table of every shipped library
and every downloadable model, with its licence and whether it allows this use;
anything that does not (such as datasets for non-commercial use only) is left
out. A Privacy page in the app: what stays on the laptop, what can leave and
when, and how to delete it all.

**F7.8 (P0) Free to run.** With no key, the organiser, assignments, reminders,
rules commands, the command model, the voice and the ears on the laptop all
work. What a key adds, and what each provider costs, is explained in plain
words.

**F7.9 (P1) Linux.** An AppImage or a `.deb`, with the systemd user unit from
PLAN.md 04b. macOS waits until there is a Mac to test on.

**F7.10 (P1) Clean uninstall.** Removes the app, asks whether to keep the
student's data and settings, and never touches the organised files: they belong
to the student.

**F7.11 (P1) Help.** "Report a problem", a short help page, and Kubo itself
answering "how do I...?" questions about Kubo.

## Quality bar for this phase

| Measure | Target |
|---|---|
| Fresh Windows 11 to Kubo's first spoken reply | under 5 minutes, base models included on a 20 Mbps connection |
| Installer size, without models | under 300 MB |
| Laptop start to Kubo ready in the tray | under 5 s |
| Crash-free sessions, from opt-in reports | at least 99.5% |
| The minimum laptop: 8 GB, 4 cores, no graphics card | every speed target in the index met, with the models F7.3 picks |
| Update from one version to the next | no data or setting lost, in a CI test |

## How it will be built

- PLAN.md section 9: PyInstaller as a one-folder build, `frontend.FRONTEND_DIST`
  found in the frozen app, `.env` moved into `DATA_DIR` and replaced by
  Settings.
- The shell's own bundler builds the Windows installer (Tauri makes MSI and NSIS
  installers); the frozen backend ships inside it as a sidecar.
- CI builds the installer on a clean Windows runner, installs it, and
  smoke-tests it: `/api/health` answers, the UI loads, the tray starts.

## Done when

- [ ] A fresh Windows 10 and Windows 11 machine each go from download to a
      spoken reply within the target, through the first run.
- [ ] An update keeps data and settings, and a rollback restores the previous
      version.
- [ ] Uninstall leaves the student's organised files untouched.
- [ ] The licence table is complete, with nothing shipped that its licence does
      not allow.
- [ ] CI builds and smoke-tests the installer on every release.

## Risks

| Risk | What we do |
|---|---|
| Unsigned installers get blocked or flagged | a code-signing certificate before the first public release |
| Antivirus software flags frozen Python apps | signing; reporting false positives to the vendors; testing with Windows Defender in CI |
| Big model downloads on slow connections | models on first use, smallest that fits, resumable |
| Many students, many problems | scrubbed reports with error ids, a help page, Kubo answering questions about itself |
| Free AI quotas change | everything core works without AI; the brain is switchable (F4.8) |

## Open questions

1. Windows first, then Linux (PLAN.md decision 6)? *Recommended: Windows first.*
2. A code-signing certificate costs money every year. Buy one, or look for a
   free signing programme for open-source projects?
3. Where do students download it: GitHub releases only, or a small website
   too?
