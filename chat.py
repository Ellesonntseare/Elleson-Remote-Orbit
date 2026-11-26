"""Transient text shared by the host and authenticated viewers."""
from dataclasses import dataclass
from functools import lru_cache
from itertools import islice
from threading import Lock
from time import monotonic
from ink import smooth_opacity

HOST = 'host'
SIZES = {'small': 20, 'medium': 30, 'large': 44}
DEFAULT_DURATION = 10
FADE_SECONDS = .6
REACTIONS = {'like': '👍', 'heart': '❤️', 'laugh': '😂', 'party': '🎉', 'fire': '🔥', 'clap': '👏'}


@dataclass(frozen=True)
class Message:
    id: int
    sender: str
    text: str
    size: str
    delay: int
    sent: float


class Chat:
    def __init__(self, clock=monotonic):
        self.clock = clock
        self.lock = Lock()
        self.messages = []
        self.sequence = 0

    def _expire(self, now):
        self.messages = [msg for msg in self.messages if now - msg.sent < msg.delay + FADE_SECONDS]

    def post(self, sender, text, size='medium', delay=DEFAULT_DURATION):
        clean = text.strip()
        if clean.startswith(':') and clean.endswith(':'):
            clean = REACTIONS.get(clean[1:-1].lower(), clean)
        if clean == '❤':
            clean = '❤️'
        if clean in REACTIONS.values():
            text, delay = clean, 2
        if type(delay) is not int or not 1 <= delay <= (2**53 - 1) // 1000:
            raise ValueError('Enter a positive whole number of seconds within the supported numeric range.')
        if size not in SIZES or not text.strip():
            raise ValueError('Enter a message and choose a valid text size.')
        with self.lock:
            now = self.clock()
            self._expire(now)
            self.sequence += 1
            self.messages.append(Message(self.sequence, sender, text, size, delay, now))

    def incoming(self, recipient, after=0):
        with self.lock:
            now = self.clock()
            self._expire(now)
            return now, [msg for msg in self.messages if msg.id > after and
                         (msg.sender != recipient or msg.text in REACTIONS.values())]


@lru_cache(maxsize=12)
def text_font(size):
    from PIL import ImageFont
    try:
        return ImageFont.truetype('segoeui.ttf', size)
    except OSError:
        return ImageFont.load_default(size=size)


def screen_lines(text, font, width):
    start = 0
    while start < len(text):
        end = min(len(text), start + width)
        newline = text.find('\n', start, end)
        if newline != -1:
            end = newline
        if font.getlength(text[start:end]) > width:
            left, right = start + 1, end
            while left < right:
                middle = (left + right + 1) // 2
                if font.getlength(text[start:middle]) <= width:
                    left = middle
                else:
                    right = middle - 1
            end = left
            space = text.rfind(' ', start, end)
            if space > start:
                end = space
        yield text[start:end]
        start = end
        while start < len(text) and text[start].isspace():
            start += 1


def paint_chat(image, messages, now):
    if not messages:
        return
    from PIL import ImageDraw
    width, height = image.size
    margin = max(8, width // 40)
    draw = ImageDraw.Draw(image)
    bottom = height - margin
    for msg in reversed(messages):
        if msg.text in REACTIONS.values():
            draw_reaction(image, msg, now)
            continue
        font = text_font(max(12, round(SIZES[msg.size] * width / 1920)))
        step = sum(font.getmetrics()) + 4
        rows = max(0, (bottom - margin) // step)
        alpha = round(255 * smooth_opacity((msg.delay + FADE_SECONDS - now + msg.sent) / FADE_SECONDS))
        if not rows:
            break
        if not alpha:
            continue
        lines = list(islice(screen_lines(msg.text, font, max(1, width - 2 * margin)), rows))
        for line in reversed(lines):
            bottom -= step
            draw.text((width // 2, bottom), line, font=font, anchor='mt',
                      fill=(255, 255, 255, alpha), stroke_width=max(1, font.size // 15),
                      stroke_fill=(0, 0, 0, alpha))
        bottom -= max(2, font.size // 5)


@lru_cache(maxsize=18)
def emoji_image(emoji, size):
    from PIL import Image, ImageDraw, ImageFont
    try:
        font = ImageFont.truetype('seguiemj.ttf', size)
    except OSError:
        font = text_font(size)
    sprite = Image.new('RGBA', (size*3, size*3))
    ImageDraw.Draw(sprite).text((size, size), emoji, font=font, embedded_color=True, fill='white')
    return sprite.crop(sprite.getbbox() or (0, 0, 1, 1))


def draw_reaction(image, msg, now):
    age = max(0, now - msg.sent)
    progress = min(1, age / (msg.delay + FADE_SECONDS))
    alpha = smooth_opacity((msg.delay + FADE_SECONDS - age) / FADE_SECONDS)
    sprite = emoji_image(msg.text, max(32, round(min(image.size)*.08))).copy()
    sprite.putalpha(sprite.getchannel('A').point(lambda p: round(p*alpha)))
    x = round(image.width*(.27 + .115*(msg.id % 5)) - sprite.width/2)
    y = round(image.height*(.91 - .23*(1-(1-progress)**2)) - sprite.height)
    image.alpha_composite(sprite, (x, y))
