# Elleson Remote Orbit

For the single-file Windows x64 app, download **Elleson-Remote-Orbit.exe** from [Releases](https://github.com/Ellesonntseare/Elleson-Remote-Orbit/releases) and double-click it. It extracts its bundled runtime to a temporary folder and removes that folder after a normal exit. To try a demo screen, run `Elleson-Remote-Orbit.exe --demo`.

The repository also contains the extracted application. Run **Launch-Orbit.bat** from that folder or rebuild the portable executable with `packaging\Build-Orbit.ps1` on Windows.

A small Windows PC screen viewer with disappearing ink visible on the host desktop. Open it from another PC or a phone. There is no account, signup, or login page.

## Share over the internet

1. Extract the entire ZIP to a folder on a Windows x64 PC or USB drive.
2. On the PC you want to share, double-click **Launch-Orbit.bat**. The bundled Python runtime and Cloudflare connector start automatically.
3. The launcher minimizes when sharing starts. Restore **Elleson Remote - Orbit** from the taskbar and open the full private HTTPS link on the other PC or phone.

Keep the launcher window open while sharing. The full link grants access to the selected screen. Orbit creates a fresh link each time it starts. Share it only with your intended viewer. Orbit uses a temporary [Cloudflare Quick Tunnel](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/).

For a test image instead of your screen, run `Launch-Orbit.bat --demo` from Command Prompt.
To keep the launcher visible at startup, run `Launch-Orbit.bat --keep-console`.

## Share on your local network

1. Extract this entire ZIP into a folder.
2. Install Python 3.11 or newer from https://www.python.org/downloads/windows/ if needed. Include the Python launcher during installation.
3. Double-click **Start-Windows.bat**. First setup downloads the two Python dependencies and needs internet.
4. The host window prints a private connection link. Press **Enter** in that window to begin sharing.
5. If Windows Firewall asks, allow Python on your **private network**.
6. Send the full private link to your other device and open it in a browser. Use the same Wi-Fi or a private VPN. Do not use the `127.0.0.1` local test address on another device.

The link opens the live screen directly; there is no login page. It grants access to the screen, so keep it private. A new link is generated every time the host starts. The link's key is removed from the browser address after connection; refresh continues the existing session for up to eight hours. To connect a new device, use the original full link from the host window.

## Draw and let it disappear

- **PC:** Hold Ctrl and move your mouse over the screen. No click is needed. Release Ctrl to finish the stroke.
- **Phone:** Tap **Draw**, then swipe with one finger. Lift your finger to finish. Tap Draw again to restore page scrolling.
- Drawings remain for **2 seconds after a stroke ends**, then fade over 0.6 seconds. Choose 1, 2, or 4 seconds using Fade.
- Clear removes all marks immediately. Ink color can be changed on a larger screen.
- Full screen is available where the browser supports it; landscape orientation helps on phones.

Ink is sent to a transparent overlay on the selected monitor of the host PC. The host sees your strokes while you draw, and they fade there too. The overlay lets clicks pass through so the host can keep using their apps. Phone finger-lift and PC Ctrl-release end the stroke. Clear removes your marks on both devices. Each viewer has separate ink; disconnecting that viewer removes its marks.

The viewer footer reports whether host ink is available. On Windows the host window should say **HOST INK ACTIVE**. If the overlay cannot start, viewing remains available and the viewer reports that host ink is unavailable.

This version does not send keyboard or mouse control commands, audio, or files.

## Stop

On the host PC, press **Ctrl+C in the host window**, or close that window. This stops sharing for everyone. The viewer's Disconnect button disconnects only that viewer.

## Emoji reactions

Choose **React** in the viewer. From the host, press **Ctrl+Alt+R**, type an emoji or a shortcut such as `:heart:`, `:like:`, `:laugh:`, `:party:`, `:fire:`, or `:clap:`, and press **Enter**. The reaction rises from the bottom of both screens and fades.

## Send fading text

- **Viewer:** Select **Text**, choose **Small**, **Medium**, or **Large**, and send a message. Enter the display time under **Seconds**. Messages default to 10 seconds.
- **Host:** Press **Ctrl+Alt+R**, type, and press **Enter**. The launcher minimizes after sending. You can also open the launcher from the taskbar. Use `/size small`, `/size medium`, or `/size large` to set your reply size. Replies default to 10 seconds. Type `/time 20` to set subsequent replies to 20 seconds.

Incoming messages appear at the bottom of the host's shared screen or the viewer's video. They fade in 0.6 seconds after their display time. Text uses the existing private connection and is discarded as it expires.

## If it does not connect

- Keep the host window open and check it says SHARING ACTIVE.
- For Orbit, make sure the host PC can reach the internet and use the full HTTPS link shown in the launcher window.
- For local network sharing, use the following checks.
- Confirm both devices can reach each other. Guest Wi-Fi and client isolation can block connections even on the same Wi-Fi name.
- Check the host's firewall rule for TCP port 8765 on a private network.
- If the host lists multiple addresses, try the one matching your Wi-Fi/Ethernet network.
- Unlock the host PC. Protected video, lock screens, and elevated Windows prompts may not be captured.
- If capture fails, the viewer shows the error and retries automatically. A session that expired or a restarted host requires the current private link.

The local network launcher uses HTTP. Use trusted Wi-Fi or a private VPN for that mode.

## Manual commands / other desktops

Windows: the launcher sets up a local virtual environment. For manual use:

```sh
python -m pip install -r requirements.txt
python host.py
```

Select a different monitor or port:

```sh
python host.py --monitor 2 --port 8766
```

Try the viewer without sharing the desktop:

```sh
python host.py --demo
```

Host desktop ink requires Windows 10/11. The host also uses standard MSS capture on macOS/X11 Linux, but these platforms have not been verified for this release and do not show a native ink overlay. macOS requires screen recording permission. A Wayland desktop may not allow MSS capture.

## Package

- `host.py`: screen capture and HTTP host.
- `ink.py`: bounded shared stroke state, validation, fading, and rasterization.
- `overlay_windows.py`: native transparent Windows desktop overlay; uses the existing Pillow dependency.
- `web/`: local browser UI; no external scripts, fonts, or CDNs.
- `Launch-Orbit.bat`: Windows internet launcher.
- `orbit.py`: Cloudflare Quick Tunnel startup and shutdown.
- `orbit_console.py`: launcher window behavior.
- `chat.py`: transient messages and text overlay rendering.
- `cloudflare/`: bundled Windows x64 Cloudflare connector and its configuration.
- `runtime-x64/`: bundled Windows x64 Python and Python dependencies for Orbit.
- `Start-Windows.bat`: optional local network launcher.
- `requirements.txt`: runtime dependencies.

Screen capture is limited to about 12 frames per second and 1600 × 1000 pixels to keep this version lightweight.

Capture conversion follows the MSS Pillow example: https://python-mss.readthedocs.io/stable/examples.html

The overlay uses Windows per-pixel alpha and does not activate or intercept mouse clicks. On supported Windows builds it requests capture exclusion so the ink is not filmed back into the viewer a second time. If exclusion is unavailable, you may also see the host's captured ink in the viewer.

Native overlays may not appear above protected screens, administrator prompts, or exclusive-fullscreen applications. Display or monitor layout changes require restarting the host.

Windows API references: https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-updatelayeredwindow and https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setwindowdisplayaffinity
