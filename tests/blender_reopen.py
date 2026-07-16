import sys

import bpy


blend_path = sys.argv[sys.argv.index("--") + 1]
bpy.ops.wm.open_mainfile(filepath=blend_path)

owned_images = [
    image
    for image in bpy.data.images
    if image.get("dla_mountain_terrain_owner") == "dla_mountain_terrain:1"
]
assert len(owned_images) >= 2, owned_images
heightmap = next(image for image in owned_images if tuple(image.size) == (128, 128))
pixel_sum = sum(list(heightmap.pixels)[0::4])
assert tuple(heightmap.size) == (128, 128)
assert heightmap.packed_file is not None
assert pixel_sum > 0.0
print("REOPEN_OK", tuple(heightmap.size), pixel_sum)
