# Heartline

Printed in Code, No. 1. A heart, raymarched from simple shapes and set in characters on line-printer paper. It beats to a synthesized track at 72 BPM, a heart at rest, and the type thickens on every beat. Under the picture, the program prints its own source, and a red bar marks the lines running in that frame.

## Run it

From this folder, with Python 3.10 or newer and FFmpeg on your path:

```
pip install -r ../requirements.txt
python heartline.py
```

That opens a live preview (press `q` to stop). To write the Reel, a master and a smaller upload copy:

```
python heartline.py --reel heartline.mp4
```

## How it is drawn, in five steps

1. **The heart.** Four ellipsoids make the chambers and a chain of capsules makes the vessels. Each is a distance function, and a smooth minimum joins them. The ventricles narrow toward the apex and squeeze with the beat.
2. **The rays.** For every character cell, four rays (2 × 2) are traced into the scene by sphere tracing. A hit is lit by one key light, and the darker the surface, the more ink it gets.
3. **The characters.** Every printable character is rendered from the font and measured for how much ink it lays down. Each cell's ink picks the character that matches it, and the whole grid is laid in one NumPy gather. On a beat, the glyphs blend toward the bold cut.
4. **The red ribbon.** The arteries print in red, like the second colour of an old printer ribbon. The same red marks the running lines in the listing.
5. **The paper.** Warm stock, tractor-feed holes and green-bar listing paper are drawn by the same file. The listing is the file itself, read from disk while it runs.
