"""Start a temporary Cloudflare Quick Tunnel for the loopback host."""

from collections import deque
from concurrent.futures import Future, TimeoutError
from contextlib import contextmanager
import os
from pathlib import Path
import re
import subprocess
import threading


ROOT = Path(__file__).resolve().parent
TUNNEL_URL = re.compile(r'https://[a-z0-9-]+\.trycloudflare\.com\b')


def read_startup(process, ready, recent):
    url = None
    connected = False
    for line in process.stdout:
        if not ready.done():
            recent.append(line.strip())
            match = TUNNEL_URL.search(line)
            if match:
                url = match.group()
            if 'Registered tunnel connection' in line:
                connected = True
            if url and connected:
                ready.set_result(url)
    if not ready.done():
        ready.set_exception(RuntimeError('Cloudflare stopped before connecting.'))


@contextmanager
def quick_tunnel(port):
    directory = ROOT / 'cloudflare'
    executable = directory / 'cloudflared.exe'
    if not executable.is_file():
        raise FileNotFoundError('cloudflare/cloudflared.exe is missing. Extract the whole ZIP.')

    # Keep any previously configured tunnels on this PC separate from this launch.
    environment = {key: value for key, value in os.environ.items() if not key.upper().startswith('TUNNEL_')}
    print('Connecting to Cloudflare…')
    with subprocess.Popen(
        [str(executable), 'tunnel', '--config', str(directory / 'quick-tunnel.yml'),
         '--no-autoupdate', '--protocol', 'http2', '--url', f'http://127.0.0.1:{port}'],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding='utf-8', errors='replace', env=environment,
    ) as process:
        ready = Future()
        recent = deque(maxlen=10)
        reader = threading.Thread(target=read_startup, args=(process, ready, recent), daemon=True)
        reader.start()
        try:
            try:
                url = ready.result(timeout=50)
            except (RuntimeError, TimeoutError) as exc:
                for line in recent.copy():
                    print(line)
                raise RuntimeError('Cloudflare could not connect. Check the internet connection and try again.') from exc
            yield url, process
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            reader.join(timeout=3)
