# Bee desktop project guide

## Startup path

`main.py` is the stable launcher. It imports `bee.app.main`, which creates the Qt application, initializes the desktop companion, and starts the Ollama readiness flow.

## Python package map

- `bee/app.py` wires application startup and the optional Windows single-instance event.
- `bee/chat.py` owns the conversation window and review-first project actions.
- `bee/dashboard.py` contains the dashboard, settings, and desktop integration screens.
- `bee/panel.py` contains the compact control panel.
- `bee/robot.py` owns Bee's animation, movement, and desktop events.
- `bee/services.py` contains background workers for Ollama, audio, speech, search, and monitoring.
- `bee/phone_bridge.py` serves the authenticated local API used by the Android app.
- `bee/notes_store.py` owns the local notebook schema, migrations, and revision-based phone sync; tombstones and conflict copies keep concurrent edits safe.
- `bee/notepad.py` provides Bee's searchable rich-text notes window with auto-save and clickable task boxes.
- `bee/code_workspace.py` provides the dock's OpenCode agent view, reviewed source edits, named build tasks, and output panels.
- `bee/project_workspace.py` validates project browsing and reviewed text-file changes.
- `bee/git_operations.py` validates Git actions requested from agent sessions.
- `bee/ssh_server.py` wraps Windows OpenSSH service controls; this module is Windows-specific.
- `bee/shared.py` provides shared Qt imports, styling, preferences, and helper functions.

## Platform boundaries

The desktop UI uses Qt. Keep operating-system calls behind an explicit platform check or a small adapter so Linux can share the main chat and project workflow. Windows-only features include native focus and power information, SAPI voices, system-audio loopback, Windows app shortcuts, and OpenSSH service controls. Add Linux behavior at the feature boundary and keep the UI usable when an integration is unavailable.

Speech output uses the operating system's default pyttsx3 driver. Android remains a native Kotlin app and connects to the desktop through the phone bridge. Its existing Android application ID and the desktop's legacy settings namespace are kept stable for upgrades and preference continuity.

## Making a change

Keep UI event handlers short and put blocking work in a `QThread` worker. Validate file paths and Git repositories in their service modules, show a review before writes, and keep user-facing errors actionable. Add a short comment when code crosses an operating-system boundary or when a safety rule is not obvious from the code.

For local development setup and platform dependencies, see the root `README.md`. Keep the named code tasks explicit and reviewable; do not turn the dock's output panel into an implicit shell.
