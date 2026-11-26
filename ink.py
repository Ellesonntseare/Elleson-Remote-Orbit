"""Validated shared drawing state and platform-independent overlay rasterizer."""
import math
from functools import lru_cache
import re
import threading
import time

class InkStore:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.lock = threading.Lock()
        self.viewers = {}

    def update(self, owner, packet):
        if not isinstance(packet, dict):
            raise ValueError('Invalid drawing packet')
        sequence, raw = packet.get('seq'), packet.get('strokes')
        if type(sequence) is not int or not 0 <= sequence <= 2**53 or not isinstance(raw, list) or len(raw) > 60:
            raise ValueError('Invalid drawing packet')
        now, total, strokes = self.clock(), 0, []
        for stroke in raw:
            if not isinstance(stroke, dict):
                raise ValueError('Invalid stroke')
            color, delay, age = stroke.get('color'), stroke.get('delay'), stroke.get('age')
            points = stroke.get('points')
            if not isinstance(color, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', color):
                raise ValueError('Invalid ink color')
            if type(delay) is not int or delay not in (1000, 2000, 4000):
                raise ValueError('Invalid fade delay')
            if age is not None and (type(age) not in (int, float) or not math.isfinite(age) or not 0 <= age <= 10000):
                raise ValueError('Invalid stroke age')
            if not isinstance(points, list) or not 1 <= len(points) <= 2000:
                raise ValueError('Invalid stroke points')
            total += len(points)
            if total > 12000:
                raise ValueError('Too many stroke points')
            normalized = []
            for point in points:
                if not isinstance(point, list) or len(point) != 2 or any(type(v) not in (int, float) or not math.isfinite(v) or not 0 <= v <= 1 for v in point):
                    raise ValueError('Invalid point coordinates')
                normalized.append(tuple(point))
            stroke_id = stroke.get('id')
            strokes.append({'id': stroke_id if type(stroke_id) is int else None,
                            'points': tuple(normalized), 'color': color, 'delay': delay / 1000,
                            'ended': None if age is None else now - age / 1000})
        with self.lock:
            previous = self.viewers.get(owner)
            if previous and sequence <= previous['seq']:
                return False
            if previous:
                endings = {s['id']: s['ended'] for s in previous['strokes']
                           if s['id'] is not None and s['ended'] is not None}
                for s in strokes:
                    if s['ended'] is not None and s['id'] in endings:
                        s['ended'] = endings[s['id']]
            if owner not in self.viewers and len(self.viewers) >= 60:
                raise ValueError('Too many drawing viewers. Try again in a minute.')
            self.viewers[owner] = {'seq': sequence, 'seen': now, 'strokes': strokes}
        return True

    def remove(self, owner):
        with self.lock:
            self.viewers.pop(owner, None)

    def remove_session(self, session):
        with self.lock:
            for owner in list(self.viewers):
                if owner.startswith(session + ":"):
                    del self.viewers[owner]

    def snapshot(self):
        now, result = self.clock(), []
        with self.lock:
            for owner, viewer in list(self.viewers.items()):
                if now - viewer['seen'] > 1:
                    for stroke in viewer['strokes']:
                        if stroke['ended'] is None:
                            stroke['ended'] = viewer['seen'] + 1
                viewer['strokes'] = [s for s in viewer['strokes'] if s['ended'] is None or now - s['ended'] < s['delay'] + .6]
                result.extend(dict(s) for s in viewer['strokes'])
                # Preserve recent sequence counters so delayed packets cannot resurrect cleared ink.
                if now - viewer['seen'] > 60:
                    del self.viewers[owner]
        return result


def smooth_opacity(remaining):
    t = max(0., min(1., remaining))
    return t*t*(3 - 2*t)


@lru_cache(maxsize=4)
def stroke_mask(size, path, width):
    from PIL import Image, ImageDraw
    w, h = size
    points = [(x*(w-1), y*(h-1)) for x, y in path]
    pad = width + 2
    left = max(0, math.floor(min(x for x, y in points)) - pad)
    top = max(0, math.floor(min(y for x, y in points)) - pad)
    right = min(w, math.ceil(max(x for x, y in points)) + pad + 1)
    bottom = min(h, math.ceil(max(y for x, y in points)) + pad + 1)
    mask = Image.new('L', ((right-left)*2, (bottom-top)*2))
    draw = ImageDraw.Draw(mask)
    samples = [((x-left)*2, (y-top)*2) for x, y in points]
    curve = [samples[0]]
    for control, following in zip(samples[1:-1], samples[2:]):
        start = curve[-1]
        end = tuple((a+b)/2 for a,b in zip(control, following))
        steps = max(1, min(20, math.ceil((math.dist(start, control)+math.dist(control, end))/8)))
        for i in range(1, steps+1):
            t = i/steps
            curve.append(tuple((1-t)**2*a + 2*(1-t)*t*b + t*t*c for a,b,c in zip(start, control, end)))
    curve.append(samples[-1])
    draw.line(curve, fill=255, width=2*width, joint='curve')
    for x, y in (curve[0], curve[-1]):
        draw.ellipse((x-width,y-width,x+width,y+width), fill=255)
    return (left, top), mask.resize((right-left, bottom-top), Image.Resampling.LANCZOS)


def render_ink(size, strokes, now, width=4):
    from PIL import Image, ImageColor
    image = Image.new('RGBA', size, (0, 0, 0, 0))
    for stroke in strokes:
        alpha = 1 if stroke['ended'] is None else smooth_opacity(1-(now-stroke['ended']-stroke['delay'])/.6)
        origin, mask = stroke_mask(size, tuple(stroke['points']), width)
        layer = Image.new('RGBA', mask.size, ImageColor.getrgb(stroke['color']))
        layer.putalpha(mask if alpha == 1 else mask.point(lambda p: round(p * alpha)))
        image.alpha_composite(layer, origin)
    return image
