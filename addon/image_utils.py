import bpy
import numpy as np


OWNER_KEY = "dla_mountain_terrain_owner"
OWNER_VALUE = "dla_mountain_terrain:1"


def unique_image_name(base_name):
    """Return an unused Blender image name without disturbing prior terrain maps."""
    base_name = base_name or "DLA_Heightmap"
    if bpy.data.images.get(base_name) is None:
        return base_name

    suffix = 1
    while bpy.data.images.get(f"{base_name}.{suffix:03d}") is not None:
        suffix += 1
    return f"{base_name}.{suffix:03d}"


def is_owned_image(image):
    return image is not None and image.get(OWNER_KEY) == OWNER_VALUE


def get_or_create_image(name, width, height, existing=None, float_buffer=True):
    image = existing if is_owned_image(existing) else None

    if image is None:
        named_image = bpy.data.images.get(name)
        if is_owned_image(named_image):
            image = named_image

    if image is None:
        image = bpy.data.images.new(
            name, width, height, alpha=True, float_buffer=float_buffer
        )
        image[OWNER_KEY] = OWNER_VALUE
    elif image.size[0] != width or image.size[1] != height:
        if image.packed_file is not None:
            image.unpack(method="REMOVE")
        image.scale(width, height)

    return image


def update_image_from_array(image, array, normalize=False):
    if normalize:
        array_min, array_max = array.min(), array.max()
        if array_max > array_min:
            array = (array - array_min) / (array_max - array_min)
        else:
            array = np.zeros_like(array)

    array = np.ascontiguousarray(array, dtype=np.float32)
    pixels = np.empty(array.size * 4, dtype=np.float32)
    flat = array.ravel()
    pixels[0::4] = flat
    pixels[1::4] = flat
    pixels[2::4] = flat
    pixels[3::4] = 1.0

    image.pixels.foreach_set(pixels)
    image.update()
    # Packing after the pixel upload is essential. Packing a new blank image first
    # causes Blender to restore blank pixels when the .blend is reopened.
    image.pack()


def create_heightmap_from_array(name, array, normalize=False, existing=None):
    height, width = array.shape
    image = get_or_create_image(
        name, width, height, existing=existing, float_buffer=True
    )
    update_image_from_array(image, array, normalize)
    return image
