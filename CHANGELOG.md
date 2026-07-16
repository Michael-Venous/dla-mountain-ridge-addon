# Changelog

## [2.1.1] - 2026-07-15

### Changed

- Target official Blender 5.2 LTS builds exclusively.
- Migrate Geometry Nodes modifier inputs to Blender 5.2's structured interface API.
- Accelerate DLA random walks with an incrementally updated empty-space distance field.
- Reduce fourfold lattice bias with circular walker boundaries and isotropically weighted diagonal steps.
- Track modifier ownership through the owned node group instead of removed modifier ID properties.
- Remove CPython 3.14 wheels and retain the CPython 3.13 wheels used by official Blender 5.2.

## [2.0.1] - 2026-07-14

### Fixed

- Add CPython 3.14 wheels so distro Blender 5.1 builds install and fall back safely when NumPy 2.5 prevents Numba loading.
- Restore the terrain UV map required for Geometry Nodes heightmap sampling.
- Create or repair a Principled preview material instead of wiring image color to Surface.

## [2.0.0] - 2026-07-14

### Fixed

- Bundle pinned Numba and llvmlite wheels instead of installing into Blender's shared modules.
- Keep the Blender UI responsive by processing DLA generation in cancellable batches.
- Pack heightmaps after pixel upload so generated terrain survives save and reopen.
- Prevent Edit Mode execution and avoid deleting or replacing unrelated Blender data.
- Resolve Geometry Nodes modifier inputs from validated interface sockets.
- Correct the Blender extension manifest and release packaging.

## [1.0.0] - 2026-07-14

### Added

- Initial release.
- DLA-based fractal mountain ridge generation.
- Real-time blur and displacement controls.
- Geometry Nodes integration.
- Numba-accelerated simulation.
