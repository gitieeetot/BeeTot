# BeeTot

**A local-first AI companion for Windows and Linux, with an Android companion for working on the go.**

[![Latest Android release](https://img.shields.io/github/v/release/gitieeetot/BeeTot?display_name=tag&label=Android%20release)](https://github.com/gitieeetot/BeeTot/releases/latest)
[![Android build workflow](https://github.com/gitieeetot/BeeTot/actions/workflows/android-build.yml/badge.svg)](https://github.com/gitieeetot/BeeTot/actions/workflows/android-build.yml)

**[Download Tot for Android](https://github.com/gitieeetot/BeeTot/releases/latest/download/TotCompanion.apk)** · [Browse all releases](https://github.com/gitieeetot/BeeTot/releases)

Bee is a desktop companion powered by local Ollama models. Tot is its Android companion for chat and remote project work. Pairing is opt-in; actions that change PC files or approve agent requests require your review.

Windows and Fedora KDE are supported desktop targets, including dual-boot use on the same laptop. Bee's desktop interface, local Ollama chat, microphone input, notes, code workspace, and phone bridge are designed to work on both. Linux uses KDE shortcuts for app and mascot toggles; Windows-only integrations include system audio loopback, Windows speech settings, SSH service controls, and Bee's built-in global shortcut listener. See [Run Bee on Linux](#run-bee-on-linux) for Fedora setup.

## Contents

- [What’s included](#whats-included)
- [Requirements](#requirements)
- [Install and run Bee](#install-and-run-bee)
- [Use Tot with Bee](#use-tot-with-bee)
- [Use Bee Notes](#use-bee-notes)
- [Use the Code and Agents dock](#use-the-code-and-agents-dock)
- [Use the local OpenCode agent](#use-the-local-opencode-agent)
- [Privacy and security](#privacy-and-security)
- [Build and test](#build-and-test)
- [Publish an Android release](#publish-an-android-release)
- [Developer guide](#developer-guide)
- [Repository layout](#repository-layout)

## What’s included

### Bee desktop

- Chat through Ollama using Qwen3:0.6b by default; Qwen3:1.7b is available for more demanding tasks.
- Optional image analysis with the local Moondream vision model.
- Optional web search. Search queries go to the search provider; AI responses are generated locally.
- English speech recognition with Vosk, Windows text-to-speech, and optional microphone or system-audio input.
- Review-first project mode for supported text files in a selected folder. Bee shows a diff before saving and backs up existing files.
- A pixel-art Queen Bee with a jeweled crown, three-frame wing flaps, gentle looping flight, and a compact top-center hive that opens on hover. The expanded hive provides Chat, Panel, Notes, Code, Audio, and Link actions, plus a compact Agent Status button that reveals the live OpenCode panel only when needed. The island folds five seconds after the pointer leaves, and clicking within it keeps it open. On Windows, `Ctrl+Alt+K` starts Bee or closes the running app, and `Ctrl+Alt+B` hides or wakes the bee while the app stays running. Fedora KDE can bind the same commands as global shortcuts; see [Fedora KDE shortcuts](docs/fedora-kde-shortcuts.md). Chat and the dashboard open in an always-on-top tool window without a taskbar button; page switching is handled from the hive. Audio Settings and Phone Link open directly from the hive without opening the dashboard. Connections keeps the phone-pairing controls and includes the OpenCode status and monitor card. The bee starts at the hive, follows eased motion within safe screen bounds, flutters her wings, and glances toward the pointer or reacts to Bee activity. Dragging now eases with the pointer; after a manual move Bee stays at that spot, and idle flights travel across the current screen before landing at a new safe resting place. Right-click Bee and choose **Exit Bee** to close the app. Chat, dashboard, settings, and the hive use a consistent dark-hive and honey-gold pixel-game palette with rounded controls and crisp monospace text. Bee and hive animation run at 30 frames per second; model, voice, and search work remains in background workers. Optional local focus awareness checks the foreground title and system-idle time every four seconds; disable it with `Ctrl+Alt+O`.
- **Bee Notes:** a local rich-text notebook with page search, tags, All/Recent/Checklist views, headings, lists, click-to-toggle checklists, callouts, code formatting, links, and tables. Notes save automatically on the computer, support `Ctrl+Shift+N` for a page and `Ctrl+S` to save immediately, and can be synced with Tot while paired; stale edits are preserved as separate conflict copies.
- **Code + Agents dock window:** a VS Code-style activity rail, Explorer with open editors, multi-file tabs, line-numbered editor, minimap, status bar, and resizable Problems/Output/Terminal panel, plus a separate OpenCode session and permission view. Named tasks include Python checks and Android builds. Every task shows its exact command and asks before running; Bee does not expose an unrestricted command prompt. File changes use a preview diff and hash check before saving.

### Tot for Android

- Chat and voice controls that use Bee and Ollama on the paired PC.
- On-device text recognition for photos, Android sharing to Google Lens, and optional local image analysis through Bee.
- **Browse Projects in Tot:** browse existing UTF-8 text files under `%USERPROFILE%\Projects`, edit supported files up to 256 KB, review the diff, and explicitly confirm before saving. Tot does not create or delete files.
- **Termux SSH:** open a Windows terminal on the PC, starting in `%USERPROFILE%\Projects`.
- **Remote VS Code:** open a VS Code Tunnel in the phone browser.
- OpenCode session and permission review, plus confirmed Git actions for the repository associated with a selected session.
- Offline Notes pages with search, tags, basic formatting, a phone cache, and manual sync through Bee's paired connection. Concurrent edits are preserved as separate conflict copies.
- An optional floating, fuzzy voxel-style pixel bee with a matching hexagonal bee-house cue and a brief sync flash after a successful Git push, plus an in-app updater for public GitHub releases.

## Requirements

- Windows 10 or later.
- Fedora KDE or another Linux desktop with a working Qt session.
- Python 3.10 or later.
- Ollama for Windows or Linux and a compatible local model.
- An internet connection for initial downloads and optional web search.
- Windows microphone privacy access for microphone input.
- Android 8.0 or later to install Tot.
- Android SDK Platform 35 and JDK 17 to build Tot.

Bee and Tot can run local AI without a paid AI API. Internet access may still be needed to download software and models, use optional web search, sign in to a VS Code Tunnel, or install updates. Model and software licenses vary.

## Install and run Bee

1. Install [Ollama for Windows](https://ollama.com/download/windows).
2. Download the default chat model:

   ```powershell
   ollama pull qwen3:0.6b
   ```

   For harder coding or reasoning tasks, optionally install:

   ```powershell
   ollama pull qwen3:1.7b
   ```

   For optional local image analysis, install Moondream when needed:

   ```powershell
   ollama pull moondream:latest
   ```

   Models are not downloaded automatically. The smaller Qwen model is generally faster on CPU; the larger model may provide better results but needs more time and memory. Bee serializes model requests, limits Ollama to two CPU threads, and selects a 2048-token context on laptops with 12 GB RAM or less (4096 tokens on larger systems). This helps keep memory use and sustained CPU load modest on lower-memory laptops.

3. Open a PowerShell terminal in the repository and install Bee’s Python dependencies:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

4. Start Bee by double-clicking `Bee.vbs`, or run it from the repository:

   ```powershell
   .\.venv\Scripts\python.exe main.py
   ```

The first use of voice input downloads and caches an English Vosk model. Enable microphone access for desktop apps in Windows Privacy settings if you use a microphone. Ambient listening is off until you explicitly enable it.

## Run Bee on Linux

Install Python 3.10 or later, a C++ runtime, PortAudio, and eSpeak NG using your distribution's package manager. On Fedora KDE, install the system packages with:

```bash
sudo dnf install python3 python3-pip portaudio-devel espeak-ng
```

The Fedora package names are listed in the [Fedora PortAudio package catalog](https://packages.fedoraproject.org/pkgs/portaudio/portaudio-devel/) and [eSpeak NG package page](https://packages.fedoraproject.org/pkgs/espeak-ng/espeak-ng/). On Debian or Ubuntu, use:

```bash
sudo apt install python3 python3-venv portaudio19-dev espeak-ng
```

Create a virtual environment, install the Linux dependency set, then run Bee:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-linux.txt
sh run-linux.sh
```

If your checkout is on a Windows partition, open it from Fedora and run the commands in the project folder. For smoother Linux use, keep a separate checkout on the Linux filesystem and pull the same GitHub repository there; do not share the Windows `.venv` between operating systems. Install Ollama for Linux and download a model as described above. Microphone input uses PortAudio. System-output capture and Windows SSH service management are Windows-only. Fedora KDE users can configure the desktop shortcuts described in [Fedora KDE shortcuts](docs/fedora-kde-shortcuts.md). The Android app can pair with Bee when both devices are connected to the same trusted network.

## Use Tot with Bee

### Pair the phone

1. Put the PC and phone on the same trusted Wi-Fi network, or connect both to the same private [Tailscale](https://tailscale.com/) network.
2. In Bee, open **Dashboard → Device & activity → Phone companion** and enable phone access.
3. In Tot, choose **Scan PC pairing QR** and scan the QR code shown by Bee. You can also enter the private address and pairing token manually.
4. Tap **Test connection** in Tot.

Bee’s phone bridge is disabled by default and binds to private network or Tailscale addresses. The PC must be awake with Bee running for Tot’s chat and in-app project browser to work.

### Browse and edit Projects

From Tot, choose **Workspace & connections → Browse Projects in Tot**. Open an existing supported text file, make edits, tap **Review diff**, then choose **Save reviewed diff** only if the changes look right. Tot supports UTF-8 text files up to 256 KB and does not create or delete files.

The in-app browser uses Bee’s paired phone connection and is limited to `%USERPROFILE%\Projects`. It excludes Git metadata, symbolic links, most hidden files, and unsupported file types. Files changed on the PC since they were opened must be reloaded before saving.

### Sync Notes

Open **Notes** in Tot to create pages that remain available offline. Pair Tot with Bee, then choose **Sync with Bee** to send pending phone edits and fetch desktop notes. Bee uses note revision numbers to detect stale edits; if the same page changed on both devices, Bee keeps the incoming version as a separate conflict copy instead of silently overwriting either edit. Deletions sync as tombstones so they are not reintroduced by another device.

### Use Bee Notes

Choose **Notes** in the desktop hive or open Notes from Bee's companion window. Pages save automatically in the user's app-data folder. Use the editor toolbar for headings, emphasis, lists, task boxes (click a box to toggle it), callouts, code, links, tables, and dividers. Search checks page titles, tags, and content. Notes stay on the computer unless you explicitly sync them through a paired Tot connection.

### Use the Code and Agents dock

Choose **Code** in the hive or **Open Code + Agents** from Bee's right-click menu. The Agents tab shows monitored OpenCode sessions, recent activity, and pending permission requests; approvals are one-time and require an explicit click. The Code tab opens a selected folder, lets you edit existing text files, and previews a diff before a reviewed save. Its task picker offers named Python syntax and unit-check commands plus an Android debug build when the Android project is available. Bee displays each command and working folder and waits for confirmation before starting it. Output, detected problems, and local service links appear in separate views; there is no general-purpose shell in the window.

### Open a PC terminal with Termux

1. Install [Termux](https://f-droid.org/packages/com.termux/).
2. In Bee’s phone companion dashboard, install Windows **OpenSSH Server** if it is missing, then start the server.
3. In Tot, choose **Workspace & connections → Termux SSH**. Scan Bee’s separate SSH QR, review the connection details, then choose **Copy command & open Termux**.
4. Paste and run the copied command in Termux. It connects to the PC and starts PowerShell in `%USERPROFILE%\Projects`.

The Projects directory is the starting location, **not an SSH sandbox**. SSH runs with your Windows account’s normal file permissions. Keep SSH on a trusted local network or private Tailscale network; never expose it with a router port-forward.

### Open the full VS Code editor

VS Code Tunnel provides a graphical editor in the phone browser; it is separate from SSH and from Tot’s in-app editor.

1. Connect to the PC using Termux SSH and start a tunnel:

   ```powershell
   code tunnel --accept-server-license-terms --name TotLaptop
   ```

2. Complete the GitHub sign-in if prompted and leave the tunnel running. Copy only the URL beginning with `https://vscode.dev/tunnel/`.
3. In Tot, open **Workspace & connections → Remote VS Code**, paste the URL, and tap **Open in browser**.
4. Once connected, use VS Code Explorer to open a project folder on the PC.

For persistent access, VS Code documents `code tunnel service install`; the PC must still be powered on, awake, and online. VS Code Tunnel runs with your Windows account’s permissions and can access files beyond `Projects`. The first connection may require signing in to the same GitHub or Microsoft account authorized for the tunnel.

### Use the local OpenCode agent

OpenCode is installed separately from Bee. This project’s `opencode.json` defaults to `ollama/qwen3:0.6b`; both configured models use two CPU threads and a 2048-token context to fit a low-memory laptop. Choose `ollama/qwen3:1.7b` from OpenCode’s `/models` menu for more demanding coding tasks. The project configuration restricts providers to local Ollama, blocks web search, and requires approval for file access, edits, shell commands, or folders outside the project.

To view sessions in Tot, enable Bee’s **OpenCode monitor** in the dashboard and restart OpenCode so its plugin loads. Monitoring is optional and off by default. Bee keeps the project’s full path on the PC; Tot sees session and project labels, activity, messages, and pending permission requests.

### OpenCode sessions and Git on Tot

On the PC, enable Bee’s **OpenCode monitor** and **Phone companion**, then pair Tot over trusted Wi-Fi or Tailscale. Open **Agents** in Tot to view sessions and messages, respond to a session, and review pending permission requests. A permission can be allowed once or denied; Tot does not remember or automatically grant approvals.

Tot’s Git controls are limited to the verified repository associated with the selected OpenCode session. Status and diff are read-only. Stage, commit, pull, and push require confirmation. Commits use staged changes; pull is fast-forward-only and refuses to run when there are local changes; push uses the configured upstream.

Optional background permission alerts are off by default. Android checks periodically when network access is available; battery restrictions, an offline PC, or disconnected Tailscale can delay notifications. Tapping an alert opens the request for review and does not approve it.

OpenCode response speed depends mainly on local Ollama inference and the selected model. Qwen3:0.6b is the faster default; Qwen3:1.7b may handle harder tasks better but is slower on modest CPUs. Tot reduces polling while the Agents panel is closed. CPU thread limits help reduce sustained load but cannot guarantee a laptop temperature.

## Privacy and security

- Chat and local model inference use Ollama on the PC; Bee does not call a cloud AI API for chat.
- Optional web search sends your search query to the search provider.
- Photos stay on the phone unless you choose Google Lens or explicitly ask Bee to analyze an image. Local image analysis sends the selected image to Ollama on your PC.
- Bee reads VS Code clipboard text only after you press **Code**. Tot’s copied-selection action is also explicit.
- Bee's optional desktop focus awareness reads the foreground window title and Windows idle duration locally. It does not save or transmit window titles; disable it with `Ctrl+Alt+O` or open the buddy's right-click menu after enabling interaction with `Ctrl+Alt+I`. The bee is draggable by default; `Ctrl+Alt+I` toggles click-through. Right-click Bee and choose **Exit Bee** to close it. The hive dock stays interactive for its buttons and right-click exit menu.
- Project edits require diff review and approval. Bee does not delete project files or run arbitrary terminal commands.
- The phone bridge uses token-authenticated HTTP, which is not encrypted by itself. Use it only on a trusted private network; use Tailscale for encrypted access away from home. Do not port-forward the bridge port or expose it to the public internet.
- OpenSSH and VS Code Tunnel are separate services and follow the Windows account’s permissions. Protect your Windows and GitHub/Microsoft accounts and stop services you no longer need.

## Build and test

### Windows app

Install the requirements as described above, then run:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

### Linux app

Install dependencies with `requirements-linux.txt`, then start Bee with `python main.py` from the activated virtual environment. Linux-specific desktop launch and mascot shortcuts can be assigned in KDE Plasma; see [Fedora KDE shortcuts](docs/fedora-kde-shortcuts.md). Windows-only system integrations are unavailable.

### Android app

With JDK 17 and Android SDK Platform 35 installed, build the debug APK from the repository root:

```powershell
.\android\gradlew.bat --no-daemon -p android :app:assembleDebug
```

The APK is written to `android\app\build\outputs\apk\debug\app-debug.apk`. Android Studio can also open the `android` directory as a project.

## Publish an Android release

The [Android build workflow](.github/workflows/android-build.yml) creates a debug APK artifact on pushes and pull requests. It is useful for previewing changes, but it is signed with a debug key and cannot update a release-signed installation. The [Android release workflow](.github/workflows/android-release.yml) builds and publishes a signed `TotCompanion.apk` when a version tag matching `android-v*` is pushed. The release workflow requires these GitHub Actions repository secrets:

- `KI_RELEASE_KEYSTORE_BASE64`
- `KI_RELEASE_STORE_PASSWORD`
- `KI_RELEASE_KEY_ALIAS`
- `KI_RELEASE_KEY_PASSWORD`

The signing keystore must remain private and must be backed up securely. Do not commit the keystore or passwords. Android accepts an in-place app update only when it is signed with the same key as the installed release. A debug-signed APK has a different signing key and cannot be updated directly by the GitHub-signed release.

After preparing a new version and confirming the signing secrets are configured, create and push a new tag:

```powershell
git tag android-v0.1.15
git push origin android-v0.1.15
```

This is an example; replace it with the next unused version tag. GitHub Actions builds the release APK and publishes it to the matching GitHub Release.

## Developer guide

See [docs/architecture.md](docs/architecture.md) for the startup flow, module responsibilities, and platform boundaries.

## Repository layout

```text
.
├── .github/workflows/       # Android build and release automation
├── .opencode/plugins/       # OpenCode integration plugins
├── android/                 # Native Android companion (Tot)
├── bee/                      # Desktop app and services
├── tests/                   # Python unit tests
├── Bee.vbs                   # Launch Bee without a terminal
├── main.py                  # Desktop application entry point
├── opencode.json            # Project-local OpenCode settings
└── requirements.txt         # Python dependencies
```

Generated build output, Python virtual environments, caches, downloaded models, local configuration, and signing keys are excluded from Git.
