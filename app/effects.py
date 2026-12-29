"""Draws the effects. The same code feeds the preview and the real wallpaper."""
import math, random
import pygame
from PIL import Image, ImageOps, ImageSequence, ImageStat

from alive import Alive
from functools import lru_cache

import cv2
import numpy as np
from colours import recolour, table
from media import Video, fit, is_video, surface

MOTION = ["Alive", "Wind", "Breathe", "Flowing water", "Drifting sky", "Glow"]
PARTICLES = {"Rain": 320, "Wavy rain": 280, "Snow": 250, "Fireflies": 70, "Embers": 160,
             "Bubbles": 70, "Falling leaves": 50, "Shooting stars": 4}
EXTRA = ["Lightning", "Fog", "Light rays", "Colour pulse", "Vignette"]
ALL = MOTION + list(PARTICLES) + EXTRA


@lru_cache(maxsize=64)
def auto_effects(path):
    """Pick a popular combination from the picture's colours. Videos play as they are."""
    if is_video(path):
        return []
    return ["Alive"] + colour_effects(path)


def colour_effects(path):
    small = decode(path)[0][0][0].resize((64, 64))  # reuses the picture the preview loads
    r, g, b = ImageStat.Stat(small).mean
    br, bg, bb = ImageStat.Stat(small.crop((0, 43, 64, 64))).mean
    if r > b * 1.5 and r > g * 1.2:
        return ["Embers", "Glow", "Vignette"]
    if bb > br * 1.3 and bb > bg:
        return ["Flowing water", "Light rays"]
    if (r + g + b) / 3 < 90:
        return ["Wavy rain", "Lightning", "Fog"] if b > r else ["Fireflies", "Glow"]
    if (r + g + b) / 3 > 170:
        return ["Snow", "Drifting sky"]
    if g > r and g > b:
        return ["Falling leaves", "Wind"]
    return ["Fireflies", "Breathe"]


@lru_cache(maxsize=6)
def decode(path):
    """[(picture, seconds)] and whether it is animated. Kept so switching back is instant."""
    frames = []
    with Image.open(path) as im:
        moving = getattr(im, "is_animated", False)
        for i, frame in enumerate(ImageSequence.Iterator(im)):
            if i == 90:
                break
            ms = frame.info.get("duration", 100) or 100
            frames.append((ImageOps.exif_transpose(frame).convert("RGB"), ms / 1000))
    return frames, moving


class Scene:
    def __init__(self, path, effects, size, match=None, trim=0, adjust=None):
        self.trim = trim
        self.adjust = adjust or {}
        self.speed = self.adjust.get("speed", 100) / 100
        self.w, self.h = w, h = size
        self.fx = set(auto_effects(path) if "Auto" in effects else effects)
        self.k = h / 1080  # keeps the preview looking like the real screen
        self.big = size
        self.frames, self.video = [], None
        self.lut = table(path, match) if match else None
        if is_video(path):
            self.video = Video(path, self.big, self.grade, trim)
        else:
            self.load(path)
        self.alive = Alive(path, self.big, self.fx) if self.fx & set(MOTION) and not self.video else None
        self.dots = [(name, [random.uniform(0, w), random.uniform(0, h), random.uniform(0.4, 1)])
                     for name, n in PARTICLES.items() if name in self.fx for _ in range(n)]
        self.layer = pygame.Surface(size, pygame.SRCALPHA)
        self.t, self.frame, self.ft, self.flash = 0.0, 0, 0.0, 0.0
        self.shade = None
        if "Vignette" in self.fx:
            alpha = Image.radial_gradient("L").resize(size).point(lambda v: max(0, v - 90))
            black = Image.new("RGBA", size, (0, 0, 0, 0))
            black.putalpha(alpha)
            self.shade = pygame.image.frombuffer(black.tobytes(), size, "RGBA").copy()

    def grade(self, rgb):
        """Colour copying, then the brightness, contrast and saturation sliders."""
        if self.lut is not None:
            rgb = recolour(rgb, self.lut)
        b, c, s = (self.adjust.get(k, 100) / 100 for k in ("brightness", "contrast", "saturation"))
        if b != 1 or c != 1:
            rgb = cv2.addWeighted(rgb, c, rgb, 0, 128 * (1 - c) + 128 * (b - 1))
        if s != 1:
            grey = cv2.cvtColor(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY), cv2.COLOR_GRAY2RGB)
            rgb = cv2.addWeighted(rgb, s, grey, 1 - s, 0)
        return rgb

    def load(self, path):
        frames = decode(path)[0]
        if frames:
            for pic, seconds in frames:
                pic = pic.crop((0, 0, pic.width, round(pic.height * (1 - self.trim))))
                pic = Image.fromarray(self.grade(np.asarray(pic)))
                self.frames.append((surface(fit(pic, self.big)), seconds))

    def draw(self, screen, dt, mouse=(0, 0)):
        dt *= self.speed
        self.t += dt
        self.ft += dt
        t, w, h, k, fx = self.t, self.w, self.h, self.k, self.fx
        if self.video:
            img = self.video.next(dt)
        else:
            if self.ft >= self.frames[self.frame][1]:
                self.frame, self.ft = (self.frame + 1) % len(self.frames), 0.0
            img = self.frames[self.frame][0]
        if self.alive:
            img = self.alive.draw(img, self.t)
        screen.blit(img, (0, 0))

        layer = self.layer
        layer.fill((0, 0, 0, 0))
        if "Light rays" in fx:
            for i in range(5):
                top = w * (0.1 + 0.2 * i) + math.sin(t * 0.3 + i) * 60 * k
                a = int(18 + 14 * math.sin(t * 0.8 + i * 2))
                pygame.draw.polygon(layer, (255, 240, 200, a),
                                    [(top, 0), (top + 70 * k, 0), (top - 250 * k, h), (top - 450 * k, h)])
        if "Fog" in fx:
            for i in range(14):
                cx = (i * w / 9 + t * (12 + i % 4 * 6) * k) % (w * 1.5) - w * 0.25
                cy = h * (0.72 + 0.2 * math.sin(i * 2.4))
                pygame.draw.ellipse(layer, (200, 205, 215, 22), (cx - 260 * k, cy - 80 * k, 520 * k, 160 * k))
        for name, d in self.dots:
            self.particle(name, d, dt)
        screen.blit(layer, (0, 0))

        if "Colour pulse" in fx:
            tint = tuple(int(14 + 14 * math.sin(t * 0.6 + p)) for p in (0, 2.1, 4.2))
            screen.fill(tint, special_flags=pygame.BLEND_RGB_ADD)
        if "Lightning" in fx:
            if random.random() < dt / 6:
                self.flash = 1.0
            if self.flash > 0.02:
                screen.fill((int(130 * self.flash),) * 3, special_flags=pygame.BLEND_RGB_ADD)
                self.flash *= 0.82
        if self.shade:
            screen.blit(self.shade, (0, 0))

    def particle(self, name, d, dt):
        x, y, s = d
        t, k, layer = self.t, self.k, self.layer
        line, dot = pygame.draw.line, pygame.draw.circle
        if name in ("Rain", "Wavy rain"):
            d[1] += 1100 * s * k * dt
            sway = math.sin(t * 1.3 + y / (130 * k)) if name == "Wavy rain" else 0.15
            d[0] += sway * 260 * k * dt
            line(layer, (190, 210, 255, int(130 * s)), (x, y), (x + sway * 9 * k, y + 24 * s * k), max(1, int(2 * s * k)))
        elif name == "Snow":
            d[1] += 80 * s * k * dt
            d[0] += math.sin(t + s * 20) * 30 * k * dt
            dot(layer, (255, 255, 255, int(220 * s)), (x, y), max(1, 4 * s * k))
        elif name in ("Fireflies", "Embers"):
            up = 25 if name == "Fireflies" else 130
            d[1] -= up * s * k * dt
            d[0] += math.sin(t * 2 * s + s * 30) * 35 * k * dt
            glow = (math.sin(t * 2 + s * 40) + 1) / 2
            rgb = (255, 225, 140) if name == "Fireflies" else (255, 120, 30)
            dot(layer, rgb + (int(55 * glow),), (x, y), max(2, 9 * s * k))
            dot(layer, rgb + (int(120 + 130 * glow),), (x, y), max(1, 3 * s * k))
        elif name == "Bubbles":
            d[1] -= 60 * s * k * dt
            d[0] += math.sin(t * 2 + s * 25) * 25 * k * dt
            dot(layer, (210, 240, 255, 150), (x, y), max(2, 11 * s * k), 1)
        elif name == "Falling leaves":
            d[1] += 90 * s * k * dt
            d[0] += math.sin(t * 1.5 + s * 30) * 90 * k * dt
            spin = t * 2 + s * 20
            dx, dy = math.cos(spin) * 11 * s * k, math.sin(spin) * 11 * s * k
            pygame.draw.polygon(layer, (215, int(90 + 110 * s), 40, 220),
                                [(x + dx, y + dy), (x - dy / 2, y + dx / 2), (x - dx, y - dy), (x + dy / 2, y - dx / 2)])
        else:  # Shooting stars
            d[0] += 900 * s * k * dt
            d[1] += 350 * s * k * dt
            for i in range(8):
                line(layer, (255, 255, 255, 220 - i * 27), (x - i * 14 * k, y - i * 5.5 * k),
                     (x - (i + 1) * 14 * k, y - (i + 1) * 5.5 * k), max(1, int(2 * k)))
        d[0] %= self.w
        d[1] %= self.h
