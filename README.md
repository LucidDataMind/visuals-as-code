# Visuals as Code

Art drawn with code by [LucidDataMind](https://luciddatamind.com). No camera and no AI video: every frame is computed from math, one point of light at a time.

## Pieces

| No. | Piece | Folder | What it is |
|---|---|---|---|
| 04 | One Line | [knot/](knot/) | A (3,5) torus knot drawn with 300,000 points, with light running around it. One seamless 12-second loop. |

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
