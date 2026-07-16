# DLA Mountain Terrain Generator for Blender

A Blender 5.2 LTS extension that generates fractal mountain ridges with a
Diffusion-Limited Aggregation (DLA) simulation, a packed heightmap, and a
non-destructive Geometry Nodes displacement pipeline.

## Examples

![DLA terrain](https://github.com/Michael-Venous/dla-mountain-ridge-addon/blob/main/demo.png)
![DLA terrain](https://github.com/Michael-Venous/dla-mountain-ridge-addon/blob/main/demo2.png)
![DLA terrain](https://github.com/Michael-Venous/dla-mountain-ridge-addon/blob/main/demo3.png)
![DLA heightmap](https://github.com/Michael-Venous/dla-mountain-ridge-addon/blob/main/code/dla_optimized.png)

## Features

- Numba-accelerated DLA with distance-field jumps and bundled runtime wheels.
- One-click, offline installation with no runtime dependency downloads.
- Cancellable generation with Blender progress reporting.
- Collision-safe creation of owned terrain, image, material, modifier, and node-group data.
- Packed heightmaps that persist when the `.blend` file is saved and reopened.
- Live blur, displacement, and subdivision controls through Geometry Nodes.

## Requirements

- Official Blender 5.2 LTS from blender.org.
- Accelerated Python 3.13 wheels are bundled for Linux x64,
  Linux ARM64, Windows x64, and Apple Silicon macOS.
- Distribution-rebuilt Blender variants with different Python or NumPy versions may use the slower
  Python fallback and display an acceleration warning.

## Installation

1. Download the release archive.
2. In Blender, open **Edit > Preferences > Get Extensions**.
3. Use the drop-down menu and select **Install from Disk...**.
4. Select the downloaded extension archive.

No separate Numba installation or internet access is required.

## Usage

1. In the 3D Viewport, press **N** and open the **DLA Terrain** tab.
2. Set the resolution, particle count, and stickiness.
3. Click **Generate DLA Terrain**. Press **Esc** to cancel an active generation.
4. Expand **Live Tweaks (Advanced)** to adjust blur scales, height multipliers,
   and subdivision level.

The first accelerated generation in a Blender session includes Numba's JIT
compilation. Later generations reuse the compiled kernel.

## Development

Validate and build with Blender's extension command:

```bash
blender --command extension validate addon
blender --command extension build --source-dir addon --output-dir dist
```

Run the Blender 5.2 smoke and persistence checks:

```bash
blender --background --factory-startup --python tests/blender_smoke.py -- "$PWD" /tmp/dla_smoke.blend
blender --background --factory-startup --python tests/blender_reopen.py -- /tmp/dla_smoke.blend
```

## License

GPL-3.0-or-later.
