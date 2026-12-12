# Visuals as Code

Art drawn with code by [LucidDataMind](https://luciddatamind.com). No camera and no AI video: every frame is computed from math, one point of light at a time.

## Pieces

| No. | Piece | Folder | What it is |
|---|---|---|---|
| 04 | One Line | [knot/](knot/) | A (3,5) torus knot drawn with 300,000 points, with light running around it. One seamless 12-second loop. |

## Printed in Code

A series in the format of a line printer: the art on top, set in characters on tractor-feed paper; one status line of values the program computes in that frame; and below, the program's own source on green-bar paper, with a red bar on the lines running now. Each piece is one standalone Python file that renders its own Reel, music included.

| No. | Piece | Folder | What it is |
|---|---|---|---|
| 1 | Heartline | [pieces/heartline/](pieces/heartline/) | A raymarched heart beating at 72 BPM. The type thickens on every beat, and the arteries print in red. |
| 2 | Tide | [pieces/tide/](pieces/tide/) | A Gerstner-wave sea under a rising red moon. The swell follows the bass, and the foam is set in lighter characters. |
| 3 | Figure Study | [pieces/figure-study/](pieces/figure-study/) | A jointed figure that stands, walks a step to each beat, then reaches overhead. Procedural motion; the joints print in red. |

Run any of them the same way:

```
cd pieces/heartline
pip install -r ../requirements.txt
python heartline.py                    # live preview
python heartline.py --reel heartline.mp4
```

You need Python 3.10 or newer and FFmpeg on your path. The listing test checks that each piece prints exactly its own file: `python -m unittest discover pieces/tests`. Fonts and packages are recorded in [LICENSES.md](LICENSES.md).

More pieces are added over time.

## Run a piece

You need Python 3.10 or newer.

```
cd knot
pip install -r requirements.txt
python knot.py
```

That opens a live window. To write a video file instead:

```
python knot.py --save knot.mp4
```

Try other knots with `--p` and `--q`. For example, `python knot.py --p 2 --q 7`.

## How it is drawn

1. **The line.** A (p,q) torus knot winds p times around a ring and q times through its hole. Each point on it comes from a few lines of trigonometry.
2. **The tube.** Hundreds of thousands of points are scattered on the skin of a thin tube that follows the line.
3. **Light.** Every point adds a little light to a buffer. A soft tone curve turns the light into colour without hard clipping, and a blurred copy at quarter size adds the glow.
4. **Motion.** The camera turns by one third of a circle per loop. A (3,5) knot looks the same after that turn, so the loop has no seam.

## Follow along

- Instagram: [@luciddatamind](https://instagram.com/luciddatamind)
- The Lucid Lab: [lab.luciddatamind.com](https://lab.luciddatamind.com)

## License

[CC BY-NC 4.0](LICENSE). You may study, share and remix this work with credit to LucidDataMind ([@luciddatamind](https://instagram.com/luciddatamind)) and a link to the license. You may not use it commercially.
