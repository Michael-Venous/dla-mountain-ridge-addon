import logging
import os

import bpy


logger = logging.getLogger(__name__)

GEONODE_GROUP_NAME = "mountain"
HEIGHTMAP_IMAGE_NAME = "DLA_Heightmap"
PLANE_OBJECT_NAME = "DLA_Terrain"
MODIFIER_NAME = "DLA_Displacement"
IMAGE_NODE_NAME = "DLA_Texture_Node"

OWNER_KEY = "dla_mountain_terrain_owner"
OWNER_VALUE = "dla_mountain_terrain:1"

SOCKET_PROPERTIES = {
    "huge_blur": ("blur_iterations_4", "NodeSocketInt"),
    "large_blur": ("blur_iterations_3", "NodeSocketInt"),
    "mid_blur": ("blur_iterations_2", "NodeSocketInt"),
    "fine_blur": ("blur_iterations_1", "NodeSocketInt"),
    "fine_mult": ("height_multiplier_1", "NodeSocketFloat"),
    "mid_mult": ("height_multiplier_2", "NodeSocketFloat"),
    "large_mult": ("height_multiplier_3", "NodeSocketFloat"),
    "huge_mult": ("height_multiplier_4", "NodeSocketFloat"),
    "final_mult": ("final_multiplier", "NodeSocketFloat"),
    "Level": ("subdivision_level", "NodeSocketInt"),
}


def _is_owned(data_block):
    return data_block is not None and data_block.get(OWNER_KEY) == OWNER_VALUE


def _mark_owned(data_block):
    data_block[OWNER_KEY] = OWNER_VALUE


def validate_node_group(node_group):
    if node_group is None or node_group.bl_idname != "GeometryNodeTree":
        raise RuntimeError("The bundled 'mountain' Geometry Nodes group is missing")

    input_sockets = {
        item.name: item
        for item in node_group.interface.items_tree
        if item.item_type == "SOCKET" and item.in_out == "INPUT"
    }
    identifiers = {}
    for socket_name, (_property_name, expected_type) in SOCKET_PROPERTIES.items():
        socket = input_sockets.get(socket_name)
        if socket is None:
            raise RuntimeError(
                f"Geometry Nodes input '{socket_name}' is missing from the asset"
            )
        if socket.socket_type != expected_type:
            raise RuntimeError(
                f"Geometry Nodes input '{socket_name}' has type "
                f"{socket.socket_type}, expected {expected_type}"
            )
        identifiers[socket_name] = socket.identifier

    image_node = node_group.nodes.get(IMAGE_NODE_NAME)
    if image_node is None or image_node.inputs.get("Image") is None:
        raise RuntimeError(
            f"Geometry Nodes image node '{IMAGE_NODE_NAME}' is missing or invalid"
        )

    return identifiers


def _append_node_group():
    asset_path = os.path.join(os.path.dirname(__file__), "assets", "dla_nodes.blend")
    if not os.path.exists(asset_path):
        raise RuntimeError(f"Geometry Nodes asset not found: {asset_path}")

    with bpy.data.libraries.load(asset_path, link=False) as (data_from, data_to):
        if GEONODE_GROUP_NAME not in data_from.node_groups:
            raise RuntimeError(
                f"Geometry Nodes asset does not contain '{GEONODE_GROUP_NAME}'"
            )
        data_to.node_groups = [GEONODE_GROUP_NAME]

    node_group = data_to.node_groups[0]
    validate_node_group(node_group)
    _mark_owned(node_group)
    return node_group


def _valid_scene_object(scene, obj):
    return obj is not None and scene.objects.get(obj.name) == obj


def _owned_terrain(scene):
    props = scene.dla_properties
    obj = props.terrain_object
    if _valid_scene_object(scene, obj) and _is_owned(obj) and obj.type == "MESH":
        return obj

    for candidate in scene.objects:
        if _is_owned(candidate) and candidate.type == "MESH":
            props.terrain_object = candidate
            return candidate

    return None


def _legacy_modifier(obj):
    if obj.name != PLANE_OBJECT_NAME or obj.type != "MESH":
        return None
    modifier = obj.modifiers.get(MODIFIER_NAME)
    if modifier is None or modifier.type != "NODES":
        return None
    node_group = modifier.node_group
    if node_group is None or node_group.name != GEONODE_GROUP_NAME:
        return None
    try:
        validate_node_group(node_group)
    except RuntimeError:
        return None
    return modifier


def _adopt_legacy_terrain(scene):
    obj = scene.objects.get(PLANE_OBJECT_NAME)
    if obj is None:
        return None
    modifier = _legacy_modifier(obj)
    if modifier is None:
        return None

    _mark_owned(obj)
    _mark_owned(modifier)
    _mark_owned(modifier.node_group)
    scene.dla_properties.terrain_object = obj
    return obj


def ensure_plane_object(scene, collection, size=10.0):
    plane = _owned_terrain(scene) or _adopt_legacy_terrain(scene)
    if plane is not None:
        return plane

    half_size = size / 2.0
    mesh = bpy.data.meshes.new(f"{PLANE_OBJECT_NAME}_Mesh")
    mesh.from_pydata(
        [
            (-half_size, -half_size, 0.0),
            (half_size, -half_size, 0.0),
            (half_size, half_size, 0.0),
            (-half_size, half_size, 0.0),
        ],
        [],
        [(0, 1, 2, 3)],
    )
    mesh.update()

    plane = bpy.data.objects.new(PLANE_OBJECT_NAME, mesh)
    (collection or scene.collection).objects.link(plane)
    plane.location = (0.0, 0.0, 0.0)
    _mark_owned(plane)
    scene.dla_properties.terrain_object = plane
    return plane


def _owned_modifier(obj):
    for modifier in obj.modifiers:
        if modifier.type == "NODES" and _is_owned(modifier):
            return modifier
    return None


def ensure_geonodes_modifier(obj):
    modifier = _owned_modifier(obj)
    if modifier is None:
        legacy = _legacy_modifier(obj)
        if legacy is not None:
            modifier = legacy
            _mark_owned(modifier)
            _mark_owned(modifier.node_group)

    if modifier is not None:
        try:
            validate_node_group(modifier.node_group)
        except RuntimeError:
            modifier.node_group = _append_node_group()
        return modifier

    modifier = obj.modifiers.new(name=MODIFIER_NAME, type="NODES")
    modifier.node_group = _append_node_group()
    _mark_owned(modifier)
    return modifier


def update_modifier_inputs(scene):
    plane = _owned_terrain(scene)
    if plane is None:
        return

    modifier = _owned_modifier(plane)
    if modifier is None or modifier.node_group is None:
        return

    try:
        identifiers = validate_node_group(modifier.node_group)
    except RuntimeError as exc:
        logger.error("Cannot update DLA modifier inputs: %s", exc)
        return

    props = scene.blur_properties
    for socket_name, (property_name, _socket_type) in SOCKET_PROPERTIES.items():
        modifier[identifiers[socket_name]] = getattr(props, property_name)
    plane.update_tag()


def ensure_terrain_setup(scene, collection=None):
    plane = ensure_plane_object(scene, collection, size=10.0)
    modifier = ensure_geonodes_modifier(plane)
    update_modifier_inputs(scene)
    return plane, modifier, modifier.node_group


def assigned_heightmap(node_group):
    validate_node_group(node_group)
    return node_group.nodes[IMAGE_NODE_NAME].inputs["Image"].default_value


def assign_heightmap_to_node_group(node_group, image):
    validate_node_group(node_group)
    image_input = node_group.nodes[IMAGE_NODE_NAME].inputs["Image"]
    if image_input.default_value != image:
        image_input.default_value = image


def register():
    pass


def unregister():
    pass
