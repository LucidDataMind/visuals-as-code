"""Figure Study: a jointed figure walks and reaches, in type.

Printed in Code, a series by LucidDataMind. CC BY-NC 4.0.
The motion is procedural: every angle comes from the code.
  python figure-study.py                  live preview
  python figure-study.py --reel out.mp4   write the Reel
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
NAME = "FIGURE STUDY"
BPM = 100                   # one step on every beat
SECONDS = 16
SEED = 1213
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

# ---- the track: kick, snare, hats, bass --------------------
def kick(dt, amp):
    """A drum hit: a falling sine that dies away."""
    sweep = 46 * dt + 3.2 * (1 - np.exp(-30 * dt))
    return amp * np.sin(2 * np.pi * sweep) * np.exp(-9 * dt)

def make_track():
    """The music, and the drum stem the figure steps to."""
    t = np.arange(SECONDS * SR) / SR
    beat = 60 / BPM
    rng = np.random.default_rng(SEED)
    noise = rng.normal(0, 1, len(t))
    bright = np.diff(noise, prepend=0.0)
    drum = kick(t % beat, 0.9)
    back = (t - beat) % (2 * beat)
    snare = 0.22 * noise * np.exp(-16 * back)
    hat = 0.05 * bright * np.exp(-70 * (t % (beat / 2)))
    step = (t // (beat / 2)).astype(int) % 8
    notes = np.array([55, 82.4, 110, 82.4,
                      65.4, 98, 130.8, 98])
    pluck = np.exp(-7 * (t % (beat / 2)))
    bass = 0.3 * pluck * np.sin(2 * np.pi * notes[step] * t)
    bar = (t // (4 * beat)).astype(int) % 4
    chords = np.array([[220, 277.2, 329.6],
                       [246.9, 293.7, 370.0],
                       [196, 246.9, 293.7],
                       [220, 261.6, 329.6]])
    pad = np.zeros((len(t), 2))
    for k in range(3):
        f = chords[bar, k]
        for side, cents in ((0, -4), (1, 4)):
            ph = 2 * np.pi * f * (1 + cents / 1200) * t
            pad[:, side] += 0.035 * np.sin(ph)
    fade = np.minimum(t / 1.0, (SECONDS - t) / 1.5)
    fade = np.clip(fade, 0, 1)
    stem = drum + snare
    mix = (stem + hat + bass)[:, None] * 0.5 + pad
    return mix * fade[:, None], stem

def beat_envelope(stem):
    """One value per frame: how hard the beat is hitting."""
    step = SR // FPS
    n = len(stem) // step
    rms = np.sqrt((stem[:n * step].reshape(n, step) ** 2)
                  .mean(axis=1))
    env, level = np.zeros(n), 0.0
    for i, v in enumerate(rms):
        level = max(v, level * 0.84)
        env[i] = level
    return env / env.max()

# ---- the scene: a figure of capsules, raymarched -----------
def capsule(p, a, b, r):
    pa, ba = p - a, b - a
    h = np.clip(pa @ ba / (ba @ ba), 0, 1)
    return np.linalg.norm(pa - h[:, None] * ba, axis=-1) - r

def swing(side, lift, fwd):
    """A unit bone: lifted out to the side, swung forward."""
    return np.array([side * np.sin(lift),
                     -np.cos(lift) * np.cos(fwd),
                     np.cos(lift) * np.sin(fwd)])

def skeleton(pose):
    """Bones and joints from a handful of angles."""
    hip = np.array([0.0, 0.98 + pose["bob"], 0.0])
    chest = hip + [0.0, 0.5, 0.03]
    head = chest + [0.0, 0.27, 0.02]
    bones = [(hip, chest, .14), (chest, head, .05),
             (head, head + [0, .02, 0], .12)]
    joints = []
    for side in (-1, 1):
        leg, arm = pose["legs"][side], pose["arms"][side]
        h = hip + [0.13 * side, -0.03, 0]
        knee = h + 0.45 * swing(side, 0.06, leg[0])
        shin = swing(side, 0.0, leg[0] - leg[1])
        ankle = knee + 0.45 * shin
        toe = ankle + [0, -0.03, 0.13]
        s = chest + [0.2 * side, -0.03, 0]
        elbow = s + 0.3 * swing(side, arm[0], arm[1])
        fore = swing(side, arm[0], arm[1] + arm[2])
        hand = elbow + 0.28 * fore
        bones += [(h, knee, .075), (knee, ankle, .06),
                  (ankle, toe, .045), (s, elbow, .05),
                  (elbow, hand, .042), (hip, h, .07),
                  (chest, s, .06)]
        joints += [knee, elbow, s, h]
    return bones, joints

def turn(points, yaw):
    c, s = np.cos(yaw), np.sin(yaw)
    rot = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    return [np.asarray(p, float) @ rot.T for p in points]

def figure(p, rig):
    """Distance to the figure, and whether it is a joint."""
    bones, joints = rig
    body = np.min([capsule(p, a, b, r) for a, b, r in bones],
                  axis=0)
    knot = np.min([np.linalg.norm(p - j, axis=-1) - 0.088
                   for j in joints], axis=0)
    return np.minimum(body, knot), knot < body + 0.004

def posed(pose):
    bones, joints = skeleton(pose)
    ends = turn([x for a, b, _ in bones for x in (a, b)],
                pose["yaw"])
    bones = [(ends[2 * k], ends[2 * k + 1], bones[k][2])
             for k in range(len(bones))]
    return bones, turn(joints, pose["yaw"])

def march(ro, rd, rig, steps=60):
    """Sphere-trace every sample ray to the figure."""
    t = np.full(len(rd), 1.4)
    hit = np.zeros(len(rd), bool)
    live = np.ones(len(rd), bool)
    for _ in range(steps):
        i = np.nonzero(live)[0]
        if i.size == 0:
            break
        d, _ = figure(ro + rd[i] * t[i, None], rig)
        t[i] += d * 0.9
        done = d < 0.003
        hit[i[done]] = True
        live[i[done | (t[i] > 6.0)]] = False
    return t, hit

def draw_scene(shot, rows, cols, cw, ch):
    """Ink per sample (2 x 2 per cell), red joints, shadow."""
    ys, xs = np.mgrid[0:rows * 2, 0:cols * 2]
    half = rows * ch / 2
    u = ((xs + 0.5) * cw / 2 - cols * cw / 2) / half
    v = (half - (ys + 0.5) * ch / 2) / half
    rd = np.stack([u, v, np.full_like(u, 1.9)], -1)
    rd = (rd / np.linalg.norm(rd, axis=-1, keepdims=True))
    rd = rd.reshape(-1, 3)
    ro = np.array([0.0, 1.15, -2.5])
    rig = posed(shot)
    t, hit = march(ro, rd, rig)
    ink = np.zeros(len(rd))
    red = np.zeros(len(rd), bool)
    floor = ~hit & (rd[:, 1] < 0)
    q = ro + rd[floor] * (-ro[1] / rd[floor, 1])[:, None]
    ink[floor] = 0.35 * np.exp(-(q[:, 0] ** 2 + q[:, 2] ** 2)
                               / 0.035)
    p = ro + rd[hit] * t[hit, None]
    n = np.stack([figure(p + o, rig)[0]
                  - figure(p - o, rig)[0]
                  for o in np.eye(3) * 0.004], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True) + 1e-9
    key = np.array([-0.5, 0.7, -0.5])
    light = 0.12 + 0.88 * np.clip(n @ key, 0, 1)
    ink[hit] = np.clip(1.05 - light, 0.1, 1)
    red[hit] = figure(p, rig)[1]
    shape = (rows * 2, cols * 2)
    return ink.reshape(shape), red.reshape(shape)

# ---- the phases: each frame runs one of these -------------
def gait(t, beat):
    """Leg and arm angles for a walk, one step a beat."""
    phase = np.pi * BPM / 60 * t
    legs, arms = {}, {}
    for side in (-1, 1):
        s = np.sin(phase + (side > 0) * np.pi)
        bend = 0.75 * max(0.0, np.cos(phase
                                      + (side > 0) * np.pi))
        legs[side] = (0.42 * s, bend)
        arms[side] = (0.12, -0.38 * s, 0.35 + 0.1 * beat)
    bob = -0.03 * abs(np.cos(phase)) - 0.02 * beat
    return legs, arms, bob

def phase_stand(t, beat):
    """The figure stands, weight on one leg, and breathes."""
    breath = 0.04 * np.sin(t * 1.7)
    legs = {-1: (0.05, 0.12), 1: (-0.08, 0.02)}
    arms = {-1: (0.1, 0.05, 0.25 + breath),
            1: (0.14, -0.05, 0.2)}
    return dict(legs=legs, arms=arms, bob=breath * 0.3,
                yaw=0.35 - 0.04 * t, knee=legs[-1][1])

def phase_walk(t, beat):
    """A walk in place, one step to each beat."""
    legs, arms, bob = gait(t, beat)
    yaw = 0.25 + 0.5 * np.sin((t - 3.0) * 0.35)
    return dict(legs=legs, arms=arms, bob=bob, yaw=yaw,
                knee=legs[-1][1])

def phase_reach(t, beat):
    """The walk settles; arms reach up; knees bounce."""
    k = min((t - 10.5) / 1.5, 1.0)
    legs, arms, bob = gait(t, beat)
    for side in arms:
        arms[side] = (0.12 + 2.6 * k, 0.1 * k, 0.2 * (1 - k))
        bend = 0.25 + 0.3 * beat
        legs[side] = (legs[side][0] * (1 - k),
                      legs[side][1] * (1 - k) + bend * k)
    yaw = 0.25 + 0.5 * np.sin(7.5 * 0.35) * (1 - k)
    return dict(legs=legs, arms=arms, bob=-0.08 * k * beat,
                yaw=yaw, knee=legs[-1][1])

PHASES = [(0.0, phase_stand), (3.0, phase_walk),
          (10.5, phase_reach)]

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
        self.trail = np.maximum(cell, self.trail * 0.72)
        level = np.round(self.trail * (len(self.ramp) - 1))
        idx = self.ramp[level.astype(int)]
        thick = 0.6 * beat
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
                 f" BEAT {beat:.2f}"
                 f" KNEE {np.degrees(shot['knee']):.0f}°")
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
