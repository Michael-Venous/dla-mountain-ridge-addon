import logging
import os

import bpy


logger = logging.getLogger(__name__)

GEONODE_GROUP_NAME = "mountain"
HEIGHTMAP_IMAGE_NAME = "DLA_Heightmap"
PLANE_OBJECT_NAME = "DLA_Terrain"
MODIFIER_NAME = "DLA_Displacement"
IMAGE_NODE_NAME = "DLA_Texture_Node"
UV_MAP_NAME = "UVMap"
MATERIAL_NAME = "DLA_Terrain_Material"
MATERIAL_IMAGE_NODE_NAME = "DLA_Heightmap_Texture"
MATERIAL_SHADER_NODE_NAME = "DLA_Terrain_Shader"
MATERIAL_OUTPUT_NODE_NAME = "DLA_Material_Output"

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


def is_owned_modifier(modifier):
    """Return whether a Geometry Nodes modifier belongs to this add-on."""
    return (
        modifier is not None
        and modifier.type == "NODES"
        and _is_owned(modifier.node_group)
    )


def _ensure_uv_map(mesh):
    """Create the UV attribute expected by the bundled Geometry Nodes asset."""
    if mesh.uv_layers.get(UV_MAP_NAME) is not None:
        return

    uv_layer = mesh.uv_layers.new(name=UV_MAP_NAME)
    if not mesh.vertices or not mesh.loops:
        return

    x_values = [vertex.co.x for vertex in mesh.vertices]
    y_values = [vertex.co.y for vertex in mesh.vertices]
    min_x, max_x = min(x_values), max(x_values)
    min_y, max_y = min(y_values), max(y_values)
    width = max_x - min_x
    height = max_y - min_y

    for loop in mesh.loops:
        coordinate = mesh.vertices[loop.vertex_index].co
        u = (coordinate.x - min_x) / width if width else 0.0
        v = (coordinate.y - min_y) / height if height else 0.0
        uv_layer.data[loop.index].uv = (u, v)

    mesh.update()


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


def is_owned_terrain(obj):
    return obj is not None and obj.type == "MESH" and _is_owned(obj)


def selected_terrain(context):
    """Return the explicitly selected owned DLA terrain, if there is one."""
    if context is None:
        return None

    active_object = getattr(context, "active_object", None)
    if is_owned_terrain(active_object):
        return active_object

    for selected in getattr(context, "selected_objects", ()):
        if is_owned_terrain(selected):
            return selected
    return None


def _owned_terrain(scene, context=None):
    props = scene.dla_properties

    selected = selected_terrain(context)
    if selected is not None and _valid_scene_object(scene, selected):
        props.terrain_object = selected
        return selected

    obj = props.terrain_object
    if _valid_scene_object(scene, obj) and is_owned_terrain(obj):
        return obj

    for candidate in scene.objects:
        if is_owned_terrain(candidate):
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
    _mark_owned(modifier.node_group)
    scene.dla_properties.terrain_object = obj
    return obj


def ensure_plane_object(scene, collection, size=10.0):
    plane = _owned_terrain(scene) or _adopt_legacy_terrain(scene)
    if plane is not None:
        _ensure_uv_map(plane.data)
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
    _ensure_uv_map(mesh)

    plane = bpy.data.objects.new(PLANE_OBJECT_NAME, mesh)
    (collection or scene.collection).objects.link(plane)
    plane.location = (0.0, 0.0, 0.0)
    _mark_owned(plane)
    scene.dla_properties.terrain_object = plane
    return plane


def create_plane_object(scene, collection, size=10.0):
    """Create a new owned terrain without reusing an earlier generation."""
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
    _ensure_uv_map(mesh)

    plane = bpy.data.objects.new(PLANE_OBJECT_NAME, mesh)
    (collection or scene.collection).objects.link(plane)
    plane.location = (0.0, 0.0, 0.0)
    _mark_owned(plane)
    scene.dla_properties.terrain_object = plane
    return plane


def _owned_modifier(obj):
    for modifier in obj.modifiers:
        if is_owned_modifier(modifier):
            return modifier
    return None


def ensure_geonodes_modifier(obj):
    modifier = _owned_modifier(obj)
    if modifier is None:
        legacy = _legacy_modifier(obj)
        if legacy is not None:
            modifier = legacy
            _mark_owned(modifier.node_group)

    if modifier is not None:
        try:
            validate_node_group(modifier.node_group)
        except RuntimeError:
            modifier.node_group = _append_node_group()
        return modifier

    modifier = obj.modifiers.new(name=MODIFIER_NAME, type="NODES")
    modifier.node_group = _append_node_group()
    return modifier


def update_modifier_inputs(scene, context=None, terrain=None):
    plane = terrain or _owned_terrain(scene, context=context)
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

    modifier_inputs = modifier.properties.inputs
    props = scene.blur_properties
    for socket_name, (property_name, _socket_type) in SOCKET_PROPERTIES.items():
        identifier = identifiers[socket_name]
        input_property = getattr(modifier_inputs, identifier, None)
        if input_property is None or not hasattr(input_property, "value"):
            logger.error(
                "Cannot update DLA modifier input '%s' (%s)",
                socket_name,
                identifier,
            )
            return
        input_property.value = getattr(props, property_name)
    plane.update_tag()


def ensure_terrain_setup(scene, collection=None):
    plane = ensure_plane_object(scene, collection, size=10.0)
    modifier = ensure_geonodes_modifier(plane)
    update_modifier_inputs(scene, terrain=plane)
    return plane, modifier, modifier.node_group


def create_terrain_setup(scene, collection=None):
    """Create a complete new terrain and its owned Geometry Nodes setup."""
    plane = create_plane_object(scene, collection, size=10.0)
    modifier = ensure_geonodes_modifier(plane)
    update_modifier_inputs(scene, terrain=plane)
    return plane, modifier, modifier.node_group


def assigned_heightmap(node_group):
    validate_node_group(node_group)
    return node_group.nodes[IMAGE_NODE_NAME].inputs["Image"].default_value


def assign_heightmap_to_node_group(node_group, image):
    validate_node_group(node_group)
    image_input = node_group.nodes[IMAGE_NODE_NAME].inputs["Image"]
    if image_input.default_value != image:
        image_input.default_value = image


def _material_using_image(obj, image):
    for slot_index, material in enumerate(obj.data.materials):
        if material is None or not material.use_nodes or material.node_tree is None:
            continue
        if any(
            node.bl_idname == "ShaderNodeTexImage" and node.image == image
            for node in material.node_tree.nodes
        ):
            return slot_index, material
    return None, None


def _owned_material(obj):
    for material in obj.data.materials:
        if _is_owned(material):
            return material
    return None


def _configure_heightmap_material(material, image):
    material.use_nodes = True
    node_tree = material.node_tree
    nodes = node_tree.nodes
    links = node_tree.links

    image_node = nodes.get(MATERIAL_IMAGE_NODE_NAME)
    if image_node is None or image_node.bl_idname != "ShaderNodeTexImage":
        image_node = next(
            (
                node
                for node in nodes
                if node.bl_idname == "ShaderNodeTexImage" and node.image == image
            ),
            None,
        )
    if image_node is None:
        image_node = nodes.new("ShaderNodeTexImage")
    image_node.name = MATERIAL_IMAGE_NODE_NAME
    image_node.label = "DLA Heightmap"
    image_node.image = image
    image_node.location = (-420.0, 120.0)

    shader = nodes.get(MATERIAL_SHADER_NODE_NAME)
    if shader is None or shader.bl_idname != "ShaderNodeBsdfPrincipled":
        shader = next(
            (node for node in nodes if node.bl_idname == "ShaderNodeBsdfPrincipled"),
            None,
        )
    if shader is None:
        shader = nodes.new("ShaderNodeBsdfPrincipled")
    shader.name = MATERIAL_SHADER_NODE_NAME
    shader.label = "DLA Terrain"
    shader.location = (-120.0, 120.0)
    shader.inputs["Roughness"].default_value = 0.65

    output = nodes.get(MATERIAL_OUTPUT_NODE_NAME)
    if output is None or output.bl_idname != "ShaderNodeOutputMaterial":
        output = next(
            (node for node in nodes if node.bl_idname == "ShaderNodeOutputMaterial"),
            None,
        )
    if output is None:
        output = nodes.new("ShaderNodeOutputMaterial")
    output.name = MATERIAL_OUTPUT_NODE_NAME
    output.location = (220.0, 120.0)

    for link in tuple(shader.inputs["Base Color"].links):
        links.remove(link)
    for link in tuple(output.inputs["Surface"].links):
        links.remove(link)
    links.new(image_node.outputs["Color"], shader.inputs["Base Color"])
    links.new(shader.outputs["BSDF"], output.inputs["Surface"])


def assign_heightmap_to_material(obj, image):
    """Assign or repair the add-on's preview material without replacing user work."""
    material = _owned_material(obj)
    if material is None:
        slot_index, material = _material_using_image(obj, image)
        if material is not None and material.users > 1:
            material = material.copy()
            obj.data.materials[slot_index] = material

    if material is None:
        if len(obj.data.materials) != 0:
            return None
        material = bpy.data.materials.new(MATERIAL_NAME)
        obj.data.materials.append(material)

    _mark_owned(material)
    _configure_heightmap_material(material, image)
    return material


def register():
    pass


def unregister():
    pass
