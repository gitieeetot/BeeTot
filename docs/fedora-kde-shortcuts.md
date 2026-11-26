# Fedora KDE global shortcuts

Bee accepts two command-line actions on Linux. Bind them as KDE global shortcuts so they work in both Plasma X11 and Wayland sessions.

1. Open **System Settings → Keyboard → Shortcuts**.
2. Choose **Add New → Command or Script** (wording can vary slightly by Plasma release).
3. Add a shortcut named **Bee app toggle** with this command, replace YOUR_USER and the folder path with the actual Bee location, such as /home/alex/Projects/Bee_Companion:

   ```text
   /bin/sh "/home/YOUR_USER/Bee_Companion/run-linux.sh" --toggle-app
   ```

4. Assign **Ctrl+Alt+K**.
5. Add **Bee mascot toggle** with:

   ```text
   /bin/sh "/home/YOUR_USER/Bee_Companion/run-linux.sh" --toggle-bee
   ```

6. Assign **Ctrl+Alt+B**.

**Ctrl+Alt+K** starts Bee when it is closed and closes the running app when pressed again. **Ctrl+Alt+B** hides or wakes the desktop bee while leaving Bee and the hive dock running. If Bee is not running, either command starts it.

KDE Plasma runs these commands as global shortcuts. Bee uses a local per-user socket to route them to an existing process, preventing duplicate copies. Hover over the compact top-center hive to expand the dock. Its status card shows whether OpenCode monitoring is off, waiting, active, or needs permission review. Enable the OpenCode monitor in Bee's dashboard to show live session status. If a key is already assigned to another KDE action, choose a free combination in the same settings page.
