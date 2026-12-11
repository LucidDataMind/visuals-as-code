# SPDX-License-Identifier: CC-BY-NC-4.0
# Copyright (c) 2026 Lucid Ventures LLC (LucidDataMind, @luciddatamind)
"""
One Line: a (3,5) torus knot drawn with 300,000 points of light.
Visuals as Code, No. 04, by LucidDataMind (@luciddatamind).

Run it:
    pip install -r requirements.txt
    python knot.py                      # live window
    python knot.py --save knot.mp4      # write one 12-second loop to a video file

Keys in the live window: Space pause, S save a still, Esc or Q quit.
"""
import argparse
import time

import cv2
import numpy as np

# ---------- palette (RGB, 0..1) ----------
INK = np.array([11, 13, 20], np.float32) / 255           # background
STOPS = np.array([[70, 228, 232],                         # cyan
                  [40, 120, 238],                         # azure
                  [72, 66, 214],                          # indigo
                  [138, 72, 214]], np.float32) / 255      # violet
WHITE = np.array([1.0, 1.0, 1.0], np.float32)


def gradient(k):
    """Map values in 0..1 to the cyan → azure → indigo → violet ramp."""
    k = np.clip(np.asarray(k, np.float32), 0, 1) * (len(STOPS) - 1)
    i = np.minimum(k.astype(int), len(STOPS) - 2)
    f = (k - i)[..., None]
    return STOPS[i] * (1 - f) + STOPS[i + 1] * f


# ---------- the knot ----------
def knot_curve(u, p, q, R, r):
    """Point on a (p,q) torus knot for curve parameter u in 0..2π, plus its tangent."""
    c = R + r * np.cos(q * u)
    pos = np.stack([c * np.cos(p * u), c * np.sin(p * u), r * np.sin(q * u) * 1.5], -1)
    dc = -r * q * np.sin(q * u)
    tan = np.stack([dc * np.cos(p * u) - c * p * np.sin(p * u),
                    dc * np.sin(p * u) + c * p * np.cos(p * u),
                    r * q * np.cos(q * u) * 1.5], -1)
    return pos, tan / np.linalg.norm(tan, axis=-1, keepdims=True)


def build(points, p, q, R, r, tube, seed):
    """Scatter points on the skin of a tube that follows the knot."""
    rng = np.random.default_rng(seed)
    u = rng.random(points) * 2 * np.pi
    centre, tan = knot_curve(u, p, q, R, r)
    up = np.array([0.0, 0.0, 1.0])
    n1 = np.cross(tan, up)
    n1 /= np.linalg.norm(n1, axis=-1, keepdims=True) + 1e-9
    n2 = np.cross(tan, n1)
    a = rng.random(points) * 2 * np.pi
    rad = tube * (0.75 + 0.25 * rng.random(points))
    pts = centre + (np.cos(a)[:, None] * n1 + np.sin(a)[:, None] * n2) * rad[:, None]
    depth = (np.sin(a) + 1) / 2                       # which side of the tube the point sits on
    k = (u / (2 * np.pi) * 2) % 1.0
    colour = gradient(1 - np.abs(2 * k - 1))           # cyan to violet and back, twice round the loop, no seam
    return u, pts.astype(np.float32), depth.astype(np.float32), colour.astype(np.float32)


# ---------- drawing ----------
class Canvas:
    """Adds light into a float buffer, then turns it into an image with glow."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.buf = np.zeros((3, h * w), np.float32)

    def clear(self):
        self.buf[:] = 0

    def add(self, x, y, rgb, weight):
        xi = np.round(x).astype(np.int64)
        yi = np.round(y).astype(np.int64)
        ok = (xi >= 0) & (xi < self.w) & (yi >= 0) & (yi < self.h)
        idx = yi[ok] * self.w + xi[ok]
        wt = np.broadcast_to(weight, x.shape)[ok]
        for c in range(3):
            self.buf[c] += np.bincount(idx, weights=rgb[ok, c] * wt, minlength=self.h * self.w)

    def image(self, exposure=1.8, bloom=0.9):
        img = self.buf.reshape(3, self.h, self.w).transpose(1, 2, 0)
        img = 1 - np.exp(-exposure * img)                         # soft tone curve, never clips hard
        small = cv2.resize(img, (self.w // 4, self.h // 4), interpolation=cv2.INTER_AREA)
        glow = cv2.GaussianBlur(small, (0, 0), 5) * 0.6 + cv2.GaussianBlur(small, (0, 0), 16) * 0.55
        glow = cv2.resize(glow, (self.w, self.h), interpolation=cv2.INTER_LINEAR)
        return np.clip(INK + img + bloom * glow, 0, 1)


def rotate(pts, yaw, tilt):
    c, s = np.cos(yaw), np.sin(yaw)
    x = pts[:, 0] * c - pts[:, 1] * s
    y = pts[:, 0] * s + pts[:, 1] * c
    z = pts[:, 2]
    ct, st = np.cos(tilt), np.sin(tilt)
    return x, y * ct - z * st, y * st + z * ct


def main():
    ap = argparse.ArgumentParser(description="A torus knot drawn with points of light.")
    ap.add_argument("--p", type=int, default=3, help="times the line winds around the axis")
    ap.add_argument("--q", type=int, default=5, help="times the line winds through the hole")
    ap.add_argument("--points", type=int, default=300_000)
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument("--height", type=int, default=1920)
    ap.add_argument("--seconds", type=float, default=12.0, help="length of one loop")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--seed", type=int, default=4)
    ap.add_argument("--save", help="write one loop to this video file instead of opening a window")
    a = ap.parse_args()

    W, H = a.width, a.height
    scale = min(W, H) / 1080
    u, pts, depth, colour = build(a.points, a.p, a.q, 330 * scale, 130 * scale, 15 * scale, a.seed)
    rng = np.random.default_rng(a.seed + 1)
    spark_u = rng.random(80) * 2 * np.pi
    spark_speed = rng.integers(1, 3, 80) * rng.choice([-1, 1], 80)
    canvas = Canvas(W, H)
    T = a.seconds

    def frame(t):
        canvas.clear()
        loop = (t % T) / T
        yaw = loop * 2 * np.pi / a.p          # a p-fold symmetric knot repeats after 1/p of a turn
        x, y, z = rotate(pts, yaw, 0.5)
        f = 1400 / (1400 + z)                  # perspective
        sx, sy = W / 2 + x * f, H / 2 + y * f
        wave = (u * 2 - loop * 2 * np.pi * 2) % (2 * np.pi)   # two waves of light travel round the loop
        pulse = np.exp(-((wave - np.pi) / 0.35) ** 2)
        w = (0.14 + 0.34 * pulse ** 2.5) * (1.2 - 0.65 * depth) * f ** 2
        col = colour * (1 - 0.35 * pulse[:, None] ** 3) + WHITE * 0.35 * pulse[:, None] ** 3
        canvas.add(sx, sy, col, w)
        for k in range(10):                    # sparks: bright heads with short tails
            su = spark_u + spark_speed * 2 * np.pi * (loop - k * 0.006)
            sp, _ = knot_curve(su, a.p, a.q, 330 * scale, 130 * scale)
            kx, ky, kz = rotate(sp.astype(np.float32), yaw, 0.5)
            kf = 1400 / (1400 + kz)
            canvas.add(W / 2 + kx * kf, H / 2 + ky * kf,
                       np.tile(WHITE, (len(su), 1)), (2.2 - k * 0.2) * kf)
        img = canvas.image()
        out = cv2.cvtColor((img * 255 + 0.5).astype(np.uint8), cv2.COLOR_RGB2BGR)
        cv2.putText(out, "@luciddatamind", (int(40 * scale), H - int(40 * scale)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7 * scale, (190, 184, 127), 1, cv2.LINE_AA)
        return out

    if a.save:
        vw = cv2.VideoWriter(a.save, cv2.VideoWriter_fourcc(*"mp4v"), a.fps, (W, H))
        n = int(T * a.fps)
        for i in range(n):
            vw.write(frame(i / a.fps))
            print(f"\rframe {i + 1}/{n}", end="", flush=True)
        vw.release()
        print(f"\nsaved {a.save}")
        return

    view = 960 / H if H > 960 else 1.0
    t0, paused, held = time.time(), False, 0.0
    while True:
        t = held if paused else time.time() - t0
        out = frame(t)
        cv2.imshow("One Line · Visuals as Code", cv2.resize(out, None, fx=view, fy=view, interpolation=cv2.INTER_AREA))
        key = cv2.waitKey(1) & 0xFF
        if key in (27, ord("q")):
            break
        if key == ord(" "):
            paused = not paused
            if paused:
                held = t
            else:
                t0 = time.time() - held
        if key == ord("s"):
            name = f"knot_{int(time.time())}.png"
            cv2.imwrite(name, out)
            print("saved", name)
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
