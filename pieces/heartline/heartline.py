"""Heartline: a heart beating in printed characters.

Printed in Code, a series by LucidDataMind. CC BY-NC 4.0.
  python heartline.py                  live preview
  python heartline.py --reel out.mp4   write the Reel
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
NAME = "HEARTLINE"
BPM = 72                    # a heart at rest
SECONDS = 16
SEED = 1211
FPS = 60
W, H = 1080, 1920
SR = 48000

FONTS = Path(__file__).resolve().parent.parent / "fonts"
REGULAR = FONTS / "CourierPrime-Regular.ttf"
BOLD = FONTS / "CourierPrime-Bold.ttf"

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

# ---- the track: lub, dub, bass, pad -----------------------
def kick(dt, amp):
    """A drum hit: a falling sine that dies away."""
    sweep = 46 * dt + 3.2 * (1 - np.exp(-30 * dt))
    return amp * np.sin(2 * np.pi * sweep) * np.exp(-9 * dt)

def make_track():
    """The music, and the beat stem the picture follows."""
    t = np.arange(SECONDS * SR) / SR
    beat = 60 / BPM
    lub = kick(t % beat, 1.0)
    dub = kick((t - 0.28 * beat) % beat, 0.55)
    bar = (t // (4 * beat)).astype(int) % 4
    root = np.array([55.0, 49.0, 43.65, 49.0])[bar]
    swell = np.exp(-2.2 * (t % beat)) * 0.35
    bass = swell * np.sin(2 * np.pi * root * t)
    pad = np.zeros((len(t), 2))
    chords = np.array([[220, 261.6, 329.6],
                       [196, 246.9, 293.7],
                       [174.6, 220, 261.6],
                       [196, 233.1, 293.7]])
    for k in range(3):
        f = chords[bar, k]
        for side, cents in ((0, -4), (1, 4)):
            ph = 2 * np.pi * f * (1 + cents / 1200) * t
            pad[:, side] += 0.05 * np.sin(ph)
    fade = np.minimum(t / 1.5, (SECONDS - t) / 2)
    fade = np.clip(fade, 0, 1)
    stem = lub + dub + bass
    mix = (stem[:, None] * 0.55 + pad) * fade[:, None]
    return mix, stem

def beat_envelope(stem):
    """One value per frame: how hard the beat is hitting."""
    step = SR // FPS
    n = len(stem) // step
    rms = np.sqrt((stem[:n * step].reshape(n, step) ** 2)
                  .mean(axis=1))
    env, level = np.zeros(n), 0.0
    for i, v in enumerate(rms):
        level = max(v, level * 0.86)
        env[i] = level
    return env / env.max()

# ---- the scene: a heart, raymarched -----------------------
def ellipsoid(p, c, r):
    k = np.linalg.norm((p - c) / r, axis=-1)
    return (k - 1) * r.min()

def capsule(p, a, b, r):
    pa, ba = p - np.array(a), np.array(b) - np.array(a)
    h = np.clip(pa @ ba / (ba @ ba), 0, 1)
    return np.linalg.norm(pa - h[:, None] * ba, axis=-1) - r

def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b + (a - b) * h - k * h * (1 - h)

AORTA = [((0.05, .40, -.05), (0.05, 1.05, -.05), .19),
         ((0.05, 1.05, -.05), (0.35, 1.28, .10), .18),
         ((0.35, 1.28, .10), (0.66, 1.05, .25), .17),
         ((0.66, 1.05, .25), (0.70, 0.50, .30), .16),
         ((0.18, 1.20, .02), (0.12, 1.55, .00), .05),
         ((0.36, 1.30, .10), (0.38, 1.62, .10), .05),
         ((0.52, 1.22, .18), (0.62, 1.55, .20), .05)]
VESSELS = [((-.15, .35, -.38), (-.06, .95, -.18), .16),
           ((-.06, .95, -.18), (-.58, 1.0, .00), .09),
           ((-.06, .95, -.18), (0.42, .86, .12), .09),
           ((-.56, .50, .08), (-.56, 1.28, .08), .11)]

def heart(p, pump):
    """Distance to the heart, and whether it is artery."""
    s = 1 - 0.07 * pump
    taper = 1 + 0.55 * np.clip(-0.1 - p[:, 1:2], 0, None)
    v = p * np.array([1, 0, 1]) * taper + p * [0, 1, 0]
    lv = ellipsoid(v, np.array([.25, -.28, .02]),
                   np.array([.62, .86, .60]) * s)
    rv = ellipsoid(v, np.array([-.30, -.08, -.22]),
                   np.array([.56, .70, .50]) * s)
    la = ellipsoid(p, np.array([.30, .52, .28]),
                   np.array([.38, .32, .35]) * (2 - s))
    ra = ellipsoid(p, np.array([-.46, .42, .06]),
                   np.array([.38, .40, .38]) * (2 - s))
    wall = smin(smin(lv, rv, .04), smin(la, ra, .1), .14)
    hollow = np.minimum(
        ellipsoid(v, np.array([.27, -.24, .02]),
                  np.array([.45, .68, .43]) * s),
        ellipsoid(v, np.array([-.32, -.04, -.22]),
                  np.array([.40, .52, .34]) * s))
    wall = np.maximum(wall, -hollow)
    wall += 0.012 * np.sin(22 * p[:, 1] + 9 * p[:, 0])
    art = np.min([capsule(p, *c) for c in AORTA], axis=0)
    vein = np.min([capsule(p, *c) for c in VESSELS], axis=0)
    d = smin(smin(wall, vein, .06), art, .06)
    return d, art < np.minimum(wall, vein)

def pose(p, shot):
    """World to heart: turn, tilt, and the section cut."""
    c, s = np.cos(shot["yaw"]), np.sin(shot["yaw"])
    x = c * p[:, 0] + s * p[:, 2]
    z = -s * p[:, 0] + c * p[:, 2]
    tc, ts = np.cos(-0.42), np.sin(-0.42)
    y = p[:, 1] - 0.15
    q = np.stack([tc * x - ts * y, ts * x + tc * y, z], -1)
    return q

def scene(p, shot):
    q = pose(p, shot)
    d, art = heart(q, shot["pump"])
    face = shot["cut"] - q[:, 2]
    return np.maximum(d, face), art & (face < d)

def march(ro, rd, shot, steps=64):
    """Sphere-trace every sample ray into the scene."""
    t = np.full(len(rd), 1.6)
    hit = np.zeros(len(rd), bool)
    live = np.ones(len(rd), bool)
    for _ in range(steps):
        i = np.nonzero(live)[0]
        if i.size == 0:
            break
        d, _ = scene(ro + rd[i] * t[i, None], shot)
        t[i] += d * 0.7
        done = d < 0.003
        hit[i[done]] = True
        live[i[done | (t[i] > 6.5)]] = False
    return t, hit

def draw_scene(shot, rows, cols, cw, ch):
    """Ink per sample (2 x 2 per cell), and the red parts."""
    ys, xs = np.mgrid[0:rows * 2, 0:cols * 2]
    half = rows * ch / 2
    u = ((xs + 0.5) * cw / 2 - cols * cw / 2) / half
    v = (half - (ys + 0.5) * ch / 2) / half
    rd = np.stack([u, v, np.full_like(u, 1.9)], -1)
    rd = (rd / np.linalg.norm(rd, axis=-1, keepdims=True))
    rd = rd.reshape(-1, 3)
    ro = np.array([0.0, 0.82, -3.2])
    t, hit = march(ro, rd, shot)
    ink = np.zeros(len(rd))
    red = np.zeros(len(rd), bool)
    p = ro + rd[hit] * t[hit, None]
    e = 0.004
    n = np.stack([scene(p + o, shot)[0]
                  - scene(p - o, shot)[0]
                  for o in np.eye(3) * e], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True) + 1e-9
    key = np.array([-0.55, 0.65, -0.52])
    diffuse = np.clip(n @ key, 0, 1)
    rim = (1 - np.abs((n * rd[hit]).sum(-1))) ** 2
    light = 0.14 + 0.86 * diffuse - 0.35 * rim
    ink[hit] = np.clip(1.06 - light, 0.08, 1)
    red[hit] = scene(p, shot)[1]
    shape = (rows * 2, cols * 2)
    return ink.reshape(shape), red.reshape(shape)

# ---- the phases: each frame runs one of these -------------
def phase_print(t, beat):
    """The printer sets the resting heart, row by row."""
    head = 0.25 + t / 1.6
    yaw = -0.35
    return dict(yaw=yaw, pump=0.0, cut=-9.0, head=head,
                read=f"PASS {min(head, 1) * 100:3.0f}%")

def phase_beat(t, beat):
    """The heart beats with the track and turns slowly."""
    yaw = -0.35 + 0.55 * np.sin((t - 1.2) * 0.45)
    return dict(yaw=yaw, pump=beat, cut=-9.0, head=2.0,
                read=f"YAW {np.degrees(yaw):+.0f}°")

def phase_section(t, beat):
    """A plane cuts the front away to show the chambers."""
    k = min((t - 11.0) / 3.0, 1.0)
    cut = -1.2 + 1.15 * (3 * k * k - 2 * k ** 3)
    yaw = -0.35 + 0.55 * np.sin((t - 1.2) * 0.45)
    return dict(yaw=yaw, pump=beat * 0.6, cut=cut, head=2.0,
                read=f"CUT {cut:+.2f}")

PHASES = [(0.0, phase_print), (1.2, phase_beat),
          (11.0, phase_section)]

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
        self.bold = glyph_atlas(BOLD, ART_SIZE)
        self.ramp = ink_ramp(self.regular)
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
        t, beat = i / FPS, float(self.env[i])
        phase = phase_at(t)
        shot = phase(t, beat)
        ink, red = draw_scene(shot, self.rows, self.cols,
                              self.cw, self.ch)
        cell = ink.reshape(self.rows, 2, self.cols, 2)
        cell = cell.mean(axis=(1, 3))
        redc = red.reshape(self.rows, 2, self.cols, 2)
        redc = redc.mean(axis=(1, 3)) > 0.5
        self.trail = np.maximum(cell, self.trail * 0.8)
        head = int(shot["head"] * self.rows)
        self.trail[head:] = 0
        level = np.round(self.trail * (len(self.ramp) - 1))
        idx = self.ramp[level.astype(int)]
        thick = 0.85 * beat * (shot["pump"] > 0)
        atlas = self.regular * (1 - thick) + self.bold * thick
        mask = print_cells(idx, atlas) * 0.93
        redm = np.kron(redc, np.ones((self.ch, self.cw)))
        page = self.paper.copy()
        y = ART_TOP + (ART_BOTTOM - ART_TOP
                       - self.rows * self.ch) // 2
        x = (W - self.cols * self.cw) // 2
        art = page[y:y + mask.shape[0], x:x + mask.shape[1]]
        lay_ink(art, mask * (1 - redm), INK)
        lay_ink(art, mask * redm, RED)
        words = (f"{NAME} F{i:04d} {t:05.2f}s {BPM}BPM"
                 f" BEAT {beat:.2f} {shot['read']}")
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
