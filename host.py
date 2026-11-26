"""Elleson Remote: explicitly started LAN screen viewer with shared host ink."""
import argparse
from chat import Chat, HOST, SIZES, DEFAULT_DURATION
from collections import deque
from contextlib import nullcontext
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
from orbit import quick_tunnel
from orbit_console import minimize_console, ReplyShortcut
import re
import sys
from ink import InkStore
from overlay_windows import WindowsOverlay, enable_dpi_awareness
from pathlib import Path
import secrets
import socket
import threading
import time
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent / 'web'

class Capture:
    def __init__(self, monitor=1, demo=False):
        self.monitor, self.demo = monitor, demo
        self.lock = threading.Lock()
        self.frame, self.error = None, 'Starting capture…'
        self.ink = None
        self.last_request = 0
        self.stop = threading.Event()

    def run(self):
        from PIL import Image, ImageDraw
        import mss
        try:
            with (nullcontext() if self.demo else mss.mss()) as screen:
                if not self.demo and not 1 <= self.monitor < len(screen.monitors):
                    raise ValueError('Selected monitor does not exist. Try --monitor 1.')
                while not self.stop.is_set():
                    if time.monotonic() - self.last_request > 3:
                        self.stop.wait(.1)
                        continue
                    started = time.monotonic()
                    try:
                        if self.demo:
                            image = Image.new('RGB', (1280, 720), '#172b43')
                            draw = ImageDraw.Draw(image)
                            draw.text((60, 60), 'DEMO SCREEN / not a remote PC', fill='white', font_size=32)
                            draw.text((60, 120), time.strftime('%H:%M:%S'), fill='#56e0bd', font_size=48)
                        else:
                            shot = screen.grab(screen.monitors[self.monitor])
                            image = Image.frombytes('RGB', shot.size, shot.bgra, 'raw', 'BGRX')
                        if self.demo and self.ink:
                            from ink import render_ink
                            image = Image.alpha_composite(image.convert('RGBA'), render_ink(image.size, self.ink.snapshot(), time.monotonic())).convert('RGB')
                        image.thumbnail((1600, 1000))
                        buffer = BytesIO()
                        image.save(buffer, 'JPEG', quality=72)
                        with self.lock:
                            self.frame, self.error = buffer.getvalue(), None
                    except Exception:
                        with self.lock:
                            self.frame, self.error = None, 'Capture unavailable. Unlock the PC and check screen-recording permission.'
                        self.stop.wait(1)
                    self.stop.wait(max(0, 1/12 - (time.monotonic() - started)))
        except Exception as exc:
            with self.lock:
                self.error = str(exc)

class Host(ThreadingHTTPServer):
    daemon_threads = True
    def __init__(self, address, password, capture, secure=False):
        self.password, self.capture = password, capture
        self.secure = secure
        self.cookie_suffix = '; Secure' if secure else ''
        self.sessions, self.attempts = {}, deque()
        self.auth_lock = threading.Lock()
        self.ink = InkStore()
        self.chat = Chat()
        self.capture.ink = self.ink
        self.overlay_ready = False
        self.overlay_message = 'Host ink overlay is starting.'
        super().__init__(address, Handler)

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # Never log passwords, cookies, or request bodies.

    def send(self, status, data, mime='application/json', cookie=None):
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', "default-src 'self'; img-src 'self' blob:; style-src 'self'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'")
        if cookie:
            self.send_header('Set-Cookie', cookie)
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def session(self):
        try:
            cookies = SimpleCookie(self.headers.get('Cookie', ''))
            return cookies['session'].value
        except Exception:
            return ''

    def authorized(self):
        with self.server.auth_lock:
            return self.server.sessions.get(self.session(), 0) > time.monotonic()

    def do_GET(self):
        url = urlsplit(self.path)
        path = url.path
        if path in ('/', '/app.js', '/style.css'):
            name = {'/':'index.html', '/app.js':'app.js', '/style.css':'style.css'}[path]
            mime = {'html':'text/html; charset=utf-8', 'js':'text/javascript; charset=utf-8', 'css':'text/css'}[name.rsplit('.', 1)[1]]
            return self.send(200, (ROOT / name).read_bytes(), mime)
        if path == '/ink-status':
            if not self.authorized():
                return self.send(401, b'{}')
            return self.send(200, json.dumps({'ready': self.server.overlay_ready, 'message': self.server.overlay_message}).encode())
        if path == '/chat':
            if not self.authorized():
                return self.send(401, b'{}')
            try:
                after = int(parse_qs(url.query).get('after', ['0'])[0])
            except ValueError:
                return self.send(400, b'{"error":"Invalid message cursor"}')
            now, messages = self.server.chat.incoming(self.session(), after)
            payload = [{'id': msg.id, 'text': msg.text, 'size': msg.size, 'delay': msg.delay,
                        'age': round(1000 * (now - msg.sent))} for msg in messages]
            return self.send(200, json.dumps(payload).encode())
        if path != '/frame':
            return self.send(404, b'{"error":"Not found"}')
        if not self.authorized():
            return self.send(401, b'{"error":"Open the private link shown on the host PC"}')
        cap = self.server.capture
        cap.last_request = time.monotonic()
        with cap.lock:
            frame, error = cap.frame, cap.error
        if error or frame is None:
            return self.send(503, json.dumps({'error': error or 'Starting capture…'}).encode())
        self.send(200, frame, 'image/jpeg')

    def do_POST(self):
        path = urlsplit(self.path).path
        # All mutations must come from our own origin (or a non-browser local client).
        origin = self.headers.get('Origin')
        scheme = 'https://' if self.server.secure else 'http://'
        if origin and origin != scheme + self.headers.get('Host', ''):
            return self.send(403, b'{"error":"Origin rejected"}')
        if path == '/logout':
            with self.server.auth_lock:
                self.server.sessions.pop(self.session(), None)
            self.server.ink.remove_session(self.session())
            return self.send(200, b'{}', cookie='session=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0' + self.server.cookie_suffix)
        if path == '/chat':
            return self.post_chat()
        if path == '/ink':
            if not self.authorized():
                return self.send(401, b'{"error":"Connection expired"}')
            if not self.server.overlay_ready:
                return self.send(503, json.dumps({'error': self.server.overlay_message}).encode())
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= 512000:
                    raise ValueError('Drawing packet too large')
                packet = json.loads(self.rfile.read(size))
                if not isinstance(packet, dict) or not isinstance(packet.get('client'), str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,64}', packet['client']):
                    raise ValueError('Invalid viewer ID')
                self.server.ink.update(self.session() + ':' + packet['client'], packet)
            except (ValueError, UnicodeError, TypeError) as exc:
                return self.send(400, json.dumps({'error': str(exc)}).encode())
            return self.send(200, b'{"ok":true}')
        if path != '/login':
            return self.send(404, b'{}')
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 1024:
                return self.send(400, b'{"error":"Invalid request"}')
            password = parse_qs(self.rfile.read(size).decode()).get('password', [''])[0]
        except (ValueError, UnicodeError):
            return self.send(400, b'{"error":"Invalid request"}')
        now = time.monotonic()
        with self.server.auth_lock:
            self.server.sessions = {key: expiry for key, expiry in self.server.sessions.items() if expiry > now}
            while self.server.attempts and now - self.server.attempts[0] > 60:
                self.server.attempts.popleft()
            if len(self.server.attempts) >= 15:
                return self.send(429, b'{"error":"Too many attempts. Wait one minute."}')
            if not secrets.compare_digest(password.encode(), self.server.password.encode()):
                self.server.attempts.append(now)
                return self.send(403, b'{"error":"This connection link is invalid. Use the current link from the host."}')
            if len(self.server.sessions) >= 20:
                return self.send(429, b'{"error":"Viewer limit reached. Restart host to clear sessions."}')
            token = secrets.token_urlsafe(32)
            self.server.sessions[token] = now + 8*3600
        self.server.capture.last_request = now
        self.send(200, b'{}', cookie=f'session={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age=28800' + self.server.cookie_suffix)

    def post_chat(self):
        if not self.authorized():
            return self.send(401, b'{"error":"Connection expired"}')
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if length <= 0:
                raise ValueError('Enter a message.')
            body = self.rfile.read(length)
            if len(body) != length:
                raise ValueError('Incomplete message.')
            fields = parse_qs(body.decode(), errors='strict')
            text = fields.get('text', [''])[0]
            size = fields.get('size', ['medium'])[0]
            delay = int(fields.get('delay', [DEFAULT_DURATION])[0])
            session = self.session()
            with self.server.auth_lock:
                expired = self.server.sessions.get(session, 0) <= time.monotonic()
                if not expired:
                    self.server.chat.post(session, text, size, delay)
        except (ValueError, UnicodeError) as exc:
            return self.send(400, json.dumps({'error': str(exc)}).encode())
        if expired:
            return self.send(401, b'{"error":"Connection expired"}')
        self.send(200, b'{}')

    def setup(self):
        super().setup()
        self.connection.settimeout(10)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--monitor', type=int, default=1)
    parser.add_argument('--demo', action='store_true', help='Show a test image instead of your desktop')
    parser.add_argument('--orbit', action='store_true', help='Share over Cloudflare Quick Tunnel')
    parser.add_argument('--keep-console', action='store_true', help='Keep the Orbit launcher visible')
    args = parser.parse_args()
    enable_dpi_awareness()
    password = secrets.token_urlsafe(24)
    capture = Capture(args.monitor, args.demo)
    bind_address = '127.0.0.1' if args.orbit else '0.0.0.0'
    server = Host((bind_address, args.port), password, capture, secure=args.orbit)
    if not args.orbit:
        print_lan_link(server.server_port, password)
    return serve(args, server, capture)

def print_lan_link(port, password):
    print('\nELLESON REMOTE — SHARED INK\n')
    print('Open this address on your other PC or phone:')
    try:
        addresses = sorted({item[4][0] for item in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)})
    except OSError:
        addresses = []
    for address in addresses:
        if not address.startswith('127.'):
            print(f'  http://{address}:{port}/#key={password}')
    print(f'  Local test: http://127.0.0.1:{port}/#key={password}')
    print(f'\nPrivate connection key: {password}')
    print('\nUse trusted Wi-Fi or a private VPN. This connection uses HTTP.')
    print('Anyone with this private link can see the selected screen while this host runs.')
    input('\nPress Enter to START sharing, or close this window to cancel. ')

def console_chat(chat, shortcut=None):
    duration = DEFAULT_DURATION
    size = 'medium'
    while True:
        try:
            text = input()
        except (EOFError, OSError):
            return
        if text.startswith('/size '):
            selection = text.removeprefix('/size ').strip().lower()
            if selection in SIZES:
                size = selection
                print(f'Text size set to {size}.')
            else:
                print('Choose /size small, /size medium, or /size large.')
        elif text.split(maxsplit=1)[:1] == ['/time']:
            try:
                seconds = int(text[5:].strip())
                if not 1 <= seconds <= (2**53 - 1) // 1000:
                    raise ValueError
            except ValueError:
                print('Use /time followed by a positive whole number of seconds.')
                continue
            duration = seconds
            print(f'Text duration set to {duration}s.')
        elif text.strip():
            chat.post(HOST, text, size, duration)
            if shortcut:
                shortcut.sent()

def serve(args, server, capture):
    overlay = None
    shortcut = ReplyShortcut()
    if sys.platform == 'win32' and not args.demo:
        try:
            overlay = WindowsOverlay(args.monitor, server.ink)
            server.overlay_ready = True
            server.overlay_message = 'Ink is visible on the host PC.'
            if not args.orbit:
                print('HOST INK ACTIVE. Drawings appear over the selected monitor.')
            if not overlay.excluded:
                print('Capture exclusion unavailable; the viewer may also see captured ink.')
        except Exception as exc:
            server.overlay_message = f'Host ink could not start: {exc}'
            print(server.overlay_message)
    elif args.demo:
        server.overlay_ready = True
        server.overlay_message = 'Demo mode: ink is included in the test screen.'
    else:
        server.overlay_message = 'Host desktop ink currently requires Windows 10/11.'
        print(server.overlay_message)
    worker = threading.Thread(target=capture.run, daemon=True)
    worker.start()
    network = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': .2}, daemon=True)
    network.start()
    try:
        tunnel = quick_tunnel(server.server_port) if args.orbit else nullcontext(None)
        with tunnel as connection:
            if connection:
                address, process = connection
                print(f'\nPrivate link\n{address}/#key={server.password}\n')
            print('SHARING ACTIVE')
            if sys.stdin and sys.stdin.isatty():
                prefix = 'Ctrl+Alt+R to reply' if shortcut.start() else 'Open launcher to reply'
                print(f'{prefix}  |  Enter to send  |  Ctrl+C to stop')
                threading.Thread(target=console_chat, args=(server.chat, shortcut), daemon=True).start()
            if args.orbit and not args.keep_console:
                minimize_console()
            while network.is_alive():
                tick_started = time.monotonic()
                animated = False
                if connection and process.poll() is not None:
                    raise RuntimeError('Cloudflare disconnected. Run Launch-Orbit.bat to get a new link.')
                if overlay:
                    try:
                        now, messages = server.chat.incoming(HOST)
                        animated = overlay.tick(messages, now)
                    except Exception as exc:
                        server.overlay_ready = False
                        server.overlay_message = f'Host ink stopped: {exc}'
                        print(server.overlay_message)
                        overlay.close()
                        overlay = None
                interval = 1/60 if animated else 1/30
                capture.stop.wait(max(0, interval - (time.monotonic() - tick_started)))
    except KeyboardInterrupt:
        print('\nSharing stopped.')
    except (RuntimeError, OSError) as exc:
        print(f'\n{exc}', file=sys.stderr)
        return 1
    finally:
        shortcut.close()
        if overlay:
            overlay.close()
        capture.stop.set()
        server.shutdown()
        server.server_close()
        worker.join(timeout=2)

if __name__ == '__main__':
    raise SystemExit(main())
