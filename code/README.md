# Standalone DLA Ridge Generator

This script generates diffusion-limited aggregation ridge maps. It retains the
random walkers and sticking probability that create DLA's recursively branching
structure, but accelerates walks through empty space with a local distance field.
A walker can jump across a circle known to contain no aggregate pixels, then
returns to individual lattice steps near the cluster. The Blender add-on combines
blurred versions of this grid and uses the result to displace a mesh.

## Install and run

```bash
python -m pip install -r code/requirements.txt
python code/generateDLA.py
```

By default, the script generates one million particle attempts at 2048x2048,
writes the final `dla_optimized.png`, and saves an animation frame after every
10,000 attempted particles.

Pass a different frame interval as the first positional argument:

```bash
python code/generateDLA.py 5000
```

Pass `0` to disable animation frames for the fastest benchmark:

```bash
python code/generateDLA.py 0
```

The numbered grayscale PNGs contain the complete stuck-particle grid at each
interval. Existing sequence directories are preserved; a numbered directory
such as `dla_frames_001` is created when necessary. Run `--help` for resolution,
particle count, stickiness, seed, output-file, and frame-directory options.
