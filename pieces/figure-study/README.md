# Figure Study

Printed in Code, No. 3. A jointed figure of capsules stands, walks and reaches up, set in characters on line-printer paper. It takes one step on every beat of a synthesized track at 100 BPM, and its joints print in red. Under the picture, the program prints its own source, and a red bar marks the lines running in that frame.

The motion is procedural. Every joint angle is computed by the code, from sines of the beat, and no motion-capture data is used.

## Run it

From this folder, with Python 3.10 or newer and FFmpeg on your path:

```
pip install -r ../requirements.txt
python figure-study.py
```

That opens a live preview (press `q` to stop). To write the Reel, a master and a smaller upload copy:

```
python figure-study.py --reel figure-study.mp4
```

## How it is drawn, in five steps

1. **The skeleton.** A hip, a chest and a head, then a leg and an arm on each side. Every bone is a direction from two angles, lifted out to the side and swung forward, so a pose is just a handful of numbers.
2. **The gait.** One step per beat: the legs swing in opposite phase, the knee bends as the leg comes through, and the arms swing against the legs. In the last phase the walk settles, the arms reach overhead and the knees bounce to the beat.
3. **The rays.** Four rays per character cell are sphere-traced to the nearest capsule. A key light sets the shading, and rays that miss fall on the floor, where a soft shadow sits under the figure.
4. **The characters.** Every printable character is measured for its ink and each cell gets the closest match, laid in one NumPy gather. Knees, elbows, shoulders and hips print in red, and the type thickens on each beat.
5. **The listing.** The file prints itself on green-bar paper below the figure, and the paper feeds to the phase that is running.
