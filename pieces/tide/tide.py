"""Tide: a night sea under a moving moon, in characters.

Printed in Code, a series by LucidDataMind. CC BY-NC 4.0.
  python tide.py                  live preview
  python tide.py --reel out.mp4   write the Reel
"""
import argparse
import inspect
import json
import os
import subprocess
import tempfile
import wave
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

# ---- the piece ---------------------------------------------
NAME = "TIDE"
BPM = 64                    # a slow swell
SECONDS = 16
SEED = 1212
FPS = 60
W, H = 1080, 1920
SR = 48000

FONTS = Path(__file__).resolve().parent.parent / "fonts"
REGULAR = FONTS / "CourierPrime-Regular.ttf"

# ---- the printer -------------------------------------------
PAPER = np.array([239, 234, 222], np.float32) / 255
INK = np.array([33, 30, 28], np.float32) / 255
RED = np.array([176, 36, 30], np.float32) / 255
BAR = np.array([214, 231, 209], np.float32) / 255
PLATEN = (0.24, 0.23, 0.21)

EDGE = 50                   # tractor strip on each side
ART_TOP, ART_BOTTOM = 40, 1090
ART_SIZE = 17               # art characters, px
STATUS_Y, STATUS_SIZE = 1112, 28
TEAR_Y = 1168
CODE_Y, CODE_SIZE, PITCH = 1180, 22, 30
MARK_ROW = 1                # the running code is fed to here

def load_font(path, size):
    return ImageFont.truetype(str(path), size)

def glyph_atlas(path, size):
    """Every printable character as an ink mask."""
    font = load_font(path, size)
    ascent, descent = font.getmetrics()
    cw, ch = round(font.getlength("M")), ascent + descent
    tiles = []
    for code in range(32, 127):
        im = Image.new("L", (cw, ch), 0)
        ImageDraw.Draw(im).text((0, 0), chr(code), font=font,
                                fill=255)
        tiles.append(np.asarray(im, np.float32) / 255)
    return np.stack(tiles)

def ink_ramp(atlas, steps=14):
    """Characters in order of the ink they lay down."""
    cover = atlas.mean(axis=(1, 2))
    goal = np.linspace(0, cover.max(), steps)
    pick = [np.abs(cover - g).argmin() for g in goal]
    return np.array(pick)

def print_cells(idx, atlas):
    """One character per cell, laid in a single gather."""
    rows, cols = idx.shape
    th, tw = atlas.shape[1:]
    tiles = atlas[idx]
    return tiles.transpose(0, 2, 1, 3).reshape(rows * th,
                                               cols * tw)

def lay_ink(page, mask, color):
    """Press an inked mask onto the paper."""
    k = mask[..., None]
    page *= 1 - k
    page += k * color

def make_paper(rng):
    """Stock with fibre, perforations and feed holes."""
    fibre = rng.normal(0, 1, (H // 4, W // 4))
    fibre = cv2.resize(cv2.GaussianBlur(fibre, (0, 0), 1.2),
                       (W, H)).astype(np.float32)
    page = PAPER * (1 + 0.02 * fibre[..., None])
    for y in range(0, H, 9):
        page[y:y + 4, EDGE - 1:EDGE + 1] *= 0.86
        page[y:y + 4, W - EDGE - 1:W - EDGE + 1] *= 0.86
    for x in range(0, W, 9):
        page[TEAR_Y - 1:TEAR_Y + 1, x:x + 4] *= 0.86
    feed_holes(page, 0, TEAR_Y, 0)
    return page

def feed_holes(page, top, bottom, shift):
    """Tractor holes down both edges, moving with paper."""
    gap = 3 * PITCH             # one hole to each green bar
    y = top + gap // 2 - shift % gap
    while y < bottom:
        if y - 9 > top and y + 9 < bottom:
            for x in (EDGE // 2, W - EDGE // 2):
                cv2.circle(page, (x, int(y)), 8, PLATEN, -1,
                           cv2.LINE_AA)
        y += gap

# ---- the listing: this file, printed ----------------------
def listing_lines():
    """The lines of the file that is running now."""
    return Path(__file__).read_text("utf-8").splitlines()

def listing_text(lines):
    """Exactly what the printer sets, line by line."""
    return [f"{n:3d} {s}" for n, s in enumerate(lines, 1)]

def build_listing(lines):
    """Print the whole file once, as tall strip of ink."""
    font = load_font(REGULAR, CODE_SIZE)
    h = (len(lines) + 40) * PITCH
    im = Image.new("L", (W, h), 0)
    draw = ImageDraw.Draw(im)
    for n, text in enumerate(listing_text(lines)):
        y = n * PITCH + 4
        draw.text((EDGE + 14, y), text, font=font, fill=255)
    return np.asarray(im, np.float32) / 255

def line_range(func):
    """First and last line of a function in this file."""
    src, first = inspect.getsourcelines(func)
    return first, first + len(src) - 1

def print_code(page, strip, scroll, first, last):
    """Green-bar paper, the listing, the red running bar."""
    view = page[CODE_Y:]
    top = int(scroll)
    ys = np.arange(top, top + len(view))
    bars = (ys // (PITCH * 3)) % 2 == 0
    view[bars] *= BAR / PAPER
    feed_holes(view, 0, len(view), top)
    lay_ink(view, strip[top:top + len(view)] * 0.92, INK)
    y0 = (first - 1) * PITCH - top
    y1 = last * PITCH - top
    y0, y1 = max(y0, 0), min(y1, len(view))
    if y1 > y0:
        view[y0:y1, EDGE + 3:EDGE + 9] = RED

def print_status(page, font, words):
    """One line of live values, in the same ink."""
    im = Image.new("L", (W - 2 * EDGE, STATUS_SIZE + 16), 0)
    ImageDraw.Draw(im).text((12, 4), words, font=font,
                            fill=255)
    mask = np.asarray(im, np.float32) / 255
    y, x = STATUS_Y, EDGE
    lay_ink(page[y:y + mask.shape[0], x:x + mask.shape[1]],
            mask * 0.95, INK)

# ---- the track: drum, rising bass, pad, surf ---------------
def kick(dt, amp):
    """A drum hit: a falling sine that dies away."""
    sweep = 46 * dt + 3.2 * (1 - np.exp(-30 * dt))
    return amp * np.sin(2 * np.pi * sweep) * np.exp(-9 * dt)

def make_track():
    """The music, and the bass stem the sea follows."""
    t = np.arange(SECONDS * SR) / SR
    beat = 60 / BPM
    drum = kick(t % (2 * beat), 0.7)
    bar = (t // (4 * beat)).astype(int) % 4
    root = np.array([36.71, 43.65, 32.70, 49.0])[bar]
    rise = np.sin(np.pi * (t % (4 * beat)) / (4 * beat))
    bass = 0.6 * rise ** 2 * np.sin(2 * np.pi * root * t)
    pad = np.zeros((len(t), 2))
    chords = np.array([[293.7, 349.2, 440.0],
                       [261.6, 349.2, 440.0],
                       [261.6, 329.6, 392.0],
                       [246.9, 293.7, 392.0]])
    for k in range(3):
        f = chords[bar, k]
        for side, cents in ((0, -5), (1, 5)):
            ph = 2 * np.pi * f * (1 + cents / 1200) * t
            pad[:, side] += 0.045 * np.sin(ph)
    rng = np.random.default_rng(SEED)
    hiss = np.fft.rfft(rng.normal(0, 1, len(t)))
    hz = np.fft.rfftfreq(len(t), 1 / SR)
    surf = np.fft.irfft(hiss / (1 + hz / 250), len(t))
    surf *= 0.06 / surf.std() * (0.3 + 0.7 * rise)
    fade = np.minimum(t / 2, (SECONDS - t) / 2)
    fade = np.clip(fade, 0, 1)
    stem = drum * 0.6 + bass
    mix = stem[:, None] * 0.5 + pad + surf[:, None]
    return mix * fade[:, None], bass

def beat_envelope(stem):
    """One value per frame: how high the bass has risen."""
    step = SR // FPS
    n = len(stem) // step
    rms = np.sqrt((stem[:n * step].reshape(n, step) ** 2)
                  .mean(axis=1))
    env, level = np.zeros(n), 0.0
    for i, v in enumerate(rms):
        level += (v - level) * 0.08
        env[i] = level
    return env / env.max()

# ---- the scene: a Gerstner sea under the moon --------------
WAVES = [  # heading (deg), length, height, steepness
    (-38, 9.0, 0.30, 0.7), (27, 6.1, 0.19, 0.8),
    (-35, 3.7, 0.11, 0.9), (28, 2.3, 0.06, 0.9),
    (-58, 1.4, 0.035, 1.0), (74, 0.9, 0.02, 1.0)]
GRAVITY = 9.81

def sea(x, z, t, swell):
    """Height, slopes and crest crowding of the sea."""
    h, sx, sz, crowd = (np.zeros_like(x) for _ in range(4))
    for deg, length, amp, steep in WAVES:
        k = 2 * np.pi / length
        a = amp * swell
        r = np.radians(deg)
        dx, dz = np.sin(r), np.cos(r)
        th = k * (dx * x + dz * z) - np.sqrt(GRAVITY * k) * t
        h += a * np.cos(th)
        sx -= a * k * dx * np.sin(th)
        sz -= a * k * dz * np.sin(th)
        crowd += steep * a * k * np.cos(th)
    return h, sx, sz, crowd

def moon_dir(shot):
    alt, az = np.radians(shot["alt"]), np.radians(shot["az"])
    return np.array([np.sin(az) * np.cos(alt), np.sin(alt),
                     np.cos(az) * np.cos(alt)])

def sky_ink(d, moon):
    """Night sky ink: heavy overhead, lighter at the edge."""
    up = np.clip(d[:, 1], 0, 1)
    glow = np.clip(d @ moon, 0, 1) ** 900
    ink = 0.5 + 0.45 * np.sqrt(up) - 0.3 * glow
    return np.clip(ink, 0, 1)

def draw_scene(shot, rows, cols, cw, ch, t):
    """Ink per sample (2 x 2 per cell), red moon, foam."""
    ys, xs = np.mgrid[0:rows * 2, 0:cols * 2]
    half = rows * ch / 2
    u = ((xs + 0.5) * cw / 2 - cols * cw / 2) / half
    v = (half - (ys + 0.5) * ch / 2) / half
    pitch = 0.05
    fwd = np.array([0, -np.sin(pitch), np.cos(pitch)])
    up = np.array([0, np.cos(pitch), np.sin(pitch)])
    rd = (u[..., None] * [1, 0, 0] + v[..., None] * up
          + 1.6 * fwd).reshape(-1, 3)
    rd /= np.linalg.norm(rd, axis=-1, keepdims=True)
    moon = moon_dir(shot)
    ink = sky_ink(rd, moon)
    red = rd @ moon > np.cos(np.radians(5.0))
    ink[red] = 0.55
    foam = np.zeros(len(rd))
    w = rd[:, 1] < -0.004
    dist = 2.6 / -rd[w, 1]
    x, z = rd[w, 0] * dist, rd[w, 2] * dist
    h, sx, sz, crowd = sea(x, z, t, shot["swell"])
    crest = h / (sum(wv[2] for wv in WAVES) * shot["swell"])
    n = np.stack([-sx, np.ones_like(sx), -sz], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    cos = -(rd[w] * n).sum(-1)
    refl = rd[w] + 2 * cos[:, None] * n
    refl[:, 1] = np.abs(refl[:, 1])
    fres = 0.04 + 0.96 * np.clip(1 - cos, 0, 1) ** 5
    glint = np.clip(refl @ moon, 0, 1) ** 40 * shot["glint"]
    water = 0.55 - 0.35 * crest + 0.25 * fres
    far = 1 - np.exp(-dist / 60)
    water = water * (1 - far) + 0.5 * far - glint
    ink[w] = np.clip(water, 0, 1)
    near = np.exp(-dist / 25)
    foam[w] = np.clip((crowd - 0.45) / 0.25, 0, 1) * near
    shape = (rows * 2, cols * 2)
    return (ink.reshape(shape), red.reshape(shape),
            foam.reshape(shape))

# ---- the phases: each frame runs one of these -------------
def phase_calm(t, bass):
    """A low swell, and the moon clears the horizon."""
    alt = 2.0 + 0.45 * t
    return dict(swell=0.5 + 0.3 * bass, alt=alt, az=-9.0,
                glint=0.4, read=f"MOON {alt:.1f}°")

def phase_swell(t, bass):
    """The swell climbs with the bass, and the crests foam."""
    alt = 2.0 + 0.45 * t
    swell = 0.55 + 1.25 * bass
    return dict(swell=swell, alt=alt, az=-9.0, glint=0.6,
                read=f"SWELL {swell:.2f}")

def phase_path(t, bass):
    """The moon climbs and lays a path across the water."""
    alt = 2.0 + 0.45 * t
    glint = 0.6 + 0.6 * min((t - 11.0) / 3.0, 1.0)
    return dict(swell=0.55 + 0.8 * bass, alt=alt, az=-9.0,
                glint=glint, read=f"PATH {glint:.2f}")

PHASES = [(0.0, phase_calm), (4.0, phase_swell),
          (11.0, phase_path)]

def phase_at(t):
    now = PHASES[0][1]
    for start, fn in PHASES:
        if t >= start:
            now = fn
    return now

# ---- the press: put one frame together ---------------------
class Press:
    """Everything that carries from one frame to the next."""

    def __init__(self):
        rng = np.random.default_rng(SEED)
        self.paper = make_paper(rng)
        self.regular = glyph_atlas(REGULAR, ART_SIZE)
        self.ramp = ink_ramp(self.regular)
        cover = self.regular.mean(axis=(1, 2))
        foam = [ord(c) - 32 for c in ".'-~"]
        foam.sort(key=lambda c: cover[c])
        self.foam = np.array(foam)
        self.ch, self.cw = self.regular.shape[1:]
        self.rows = (ART_BOTTOM - ART_TOP) // self.ch
        self.cols = (W - 2 * EDGE - 24) // self.cw
        self.trail = np.zeros((self.rows, self.cols))
        self.strip = build_listing(listing_lines())
        first, _ = line_range(PHASES[0][1])
        self.scroll = max((first - 1 - MARK_ROW) * PITCH, 0)
        self.status_font = load_font(REGULAR, STATUS_SIZE)
        self.mix, stem = make_track()
        self.env = beat_envelope(stem)

    def frame(self, i):
        t, bass = i / FPS, float(self.env[i])
        phase = phase_at(t)
        shot = phase(t, bass)
        size = (self.rows, self.cols, self.cw, self.ch)
        ink, red, foam = draw_scene(shot, *size, t)
        cells = (self.rows, 2, self.cols, 2)
        cell = ink.reshape(cells).mean(axis=(1, 3))
        redc = red.reshape(cells).mean(axis=(1, 3)) > 0.4
        froth = foam.reshape(cells).mean(axis=(1, 3))
        self.trail = np.maximum(cell, self.trail * 0.5)
        level = np.round(self.trail * (len(self.ramp) - 1))
        idx = self.ramp[level.astype(int)]
        spray = froth > 0.2
        pick = np.minimum(froth * len(self.foam), 3.99)
        idx[spray] = self.foam[pick[spray].astype(int)]
        mask = print_cells(idx, self.regular) * 0.93
        redm = np.kron(redc, np.ones((self.ch, self.cw)))
        page = self.paper.copy()
        y = ART_TOP + (ART_BOTTOM - ART_TOP
                       - self.rows * self.ch) // 2
        x = (W - self.cols * self.cw) // 2
        art = page[y:y + mask.shape[0], x:x + mask.shape[1]]
        lay_ink(art, mask * (1 - redm), INK)
        lay_ink(art, mask * redm, RED)
        words = (f"{NAME} F{i:04d} {t:05.2f}s {BPM}BPM"
                 f" BASS {bass:.2f} {shot['read']}")
        print_status(page, self.status_font, words)
        first, last = line_range(phase)
        goal = max((first - 1 - MARK_ROW) * PITCH, 0)
        self.scroll += (goal - self.scroll) * 0.06
        print_code(page, self.strip, self.scroll, first, last)
        return (np.clip(page, 0, 1) * 255).astype(np.uint8)

# ---- out: a window, or a Reel ------------------------------
def write_wav(path, mix):
    """Round off the peaks softly, then write 16-bit PCM."""
    mix = np.tanh(2 * mix / np.abs(mix).max()) / np.tanh(2)
    pcm = (mix * 32000).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())

def loudness(wav):
    """Measure the track, then aim it at -14 LUFS."""
    aim = "loudnorm=I=-14:TP=-3.5:LRA=11"
    err = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(wav), "-af",
         aim + ":print_format=json", "-f", "null", "-"],
        capture_output=True, text=True).stderr
    m = json.loads(err[err.rindex("{"):])
    return (f"{aim}:linear=true:measured_I={m['input_i']}"
            f":measured_TP={m['input_tp']}"
            f":measured_LRA={m['input_lra']}"
            f":measured_thresh={m['input_thresh']}"
            f":offset={m['target_offset']},aresample={SR}")

def write_reel(out):
    """Pipe raw frames to FFmpeg: a master, then an upload."""
    press, out = Press(), Path(out)
    tmp = Path(tempfile.mkdtemp())
    write_wav(tmp / "track.wav", press.mix)
    part = out.with_name(out.stem + ".part.mp4")
    ff = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error",
         "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{W}x{H}", "-r", str(FPS),
         "-i", "-", "-i", str(tmp / "track.wav"),
         "-af", loudness(tmp / "track.wav"),
         "-c:v", "libx264",
         "-preset", "medium", "-crf", "16", "-pix_fmt",
         "yuv420p", "-c:a", "aac", "-b:a", "192k",
         "-movflags", "+faststart", str(part)],
        stdin=subprocess.PIPE)
    for i in range(SECONDS * FPS):
        ff.stdin.write(press.frame(i).tobytes())
    ff.stdin.close()
    if ff.wait() == 0:
        part.replace(out)
        upload_copy(out, tmp)

def upload_copy(master, tmp):
    """Two-pass H.264 sized to fit a 3.8 MB web upload."""
    kbps = int((3.65e6 * 8 / SECONDS - 128e3) / 1000)
    out = master.with_name(master.stem + "-upload.mp4")
    part = out.with_name(out.stem + ".part.mp4")
    base = ["ffmpeg", "-y", "-loglevel", "error", "-i",
            str(master), "-c:v", "libx264", "-preset", "slow",
            "-b:v", f"{kbps}k", "-pix_fmt", "yuv420p",
            "-passlogfile", str(tmp / "pass")]
    subprocess.run(base + ["-pass", "1", "-an", "-f", "mp4",
                           os.devnull], check=True)
    second = ["-pass", "2", "-c:a", "aac", "-b:a", "128k",
              "-movflags", "+faststart", str(part)]
    subprocess.run(base + second, check=True)
    part.replace(out)

def preview():
    press = Press()
    for i in range(SECONDS * FPS):
        rgb = cv2.resize(press.frame(i), (W // 2, H // 2))
        cv2.imshow(NAME, cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--reel", help="write the Reel here")
    args = ap.parse_args()
    write_reel(args.reel) if args.reel else preview()
