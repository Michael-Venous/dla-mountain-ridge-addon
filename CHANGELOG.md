# Changelog

## [2.0.0] - 2026-07-14

### Fixed

- Bundle pinned Numba and llvmlite wheels instead of installing into Blender's shared modules.
- Keep the Blender UI responsive by processing DLA generation in cancellable batches.
- Pack heightmaps after pixel upload so generated terrain survives save and reopen.
- Prevent Edit Mode execution and avoid deleting or replacing unrelated Blender data.
- Resolve Geometry Nodes modifier inputs from validated interface sockets.
- Restore the terrain UV map required for Geometry Nodes heightmap sampling.
- Create or repair a Principled preview material instead of wiring image color to Surface.
- Correct the Blender extension manifest and release packaging.

## [1.0.0] - 2026-07-14

### Added

- Initial release.
- DLA-based fractal mountain ridge generation.
- Real-time blur and displacement controls.
- Geometry Nodes integration.
- Numba-accelerated simulation.
