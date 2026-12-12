# Tide

Printed in Code, No. 2. A night sea built from six Gerstner waves under a rising moon, set in characters on line-printer paper. The swell rises with the bass of a synthesized track at 64 BPM, crests that crowd together turn to foam set in lighter characters, the moon prints in red, and its light lays a path across the water. Under the picture, the program prints its own source, and a red bar marks the lines running in that frame.

## Run it

From this folder, with Python 3.10 or newer and FFmpeg on your path:

```
pip install -r ../requirements.txt
python tide.py
```

That opens a live preview (press `q` to stop). To write the Reel, a master and a smaller upload copy:

```
python tide.py --reel tide.mp4
```

## How it is drawn, in five steps

1. **The sea.** Six Gerstner waves, each with its own heading, length and height, travel at the speed deep water gives them. Their sum gives the height and slope of the sea at any point.
2. **The rays.** Four rays per character cell leave a camera above the water. Rays that point up see the night sky. Rays that point down meet the sea, which takes its ink from the wave height, a Fresnel term and the moon's glint.
3. **The foam.** Where crests crowd together, the surface would fold over. Those cells switch to light characters: dots, ticks, dashes and tildes.
4. **The characters.** Every printable character is measured for its ink and each cell gets the closest match, laid in one NumPy gather. The moon's disc prints in red.
5. **The swell.** The track's bass rises and falls across each bar. Its envelope, read per frame before rendering, sets the height of the waves.
