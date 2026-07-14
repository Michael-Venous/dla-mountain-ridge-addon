import os
import sys

import bpy


repo_root = os.path.abspath(sys.argv[sys.argv.index("--") + 1])
output_path = os.path.abspath(sys.argv[sys.argv.index("--") + 2])
sys.path.insert(0, repo_root)

import addon  # noqa: E402
from addon import geonodes, image_utils  # noqa: E402


addon.register()

foreign_camera_data = bpy.data.cameras.new("Foreign_DLA_Camera")
foreign_object = bpy.data.objects.new(geonodes.PLANE_OBJECT_NAME, foreign_camera_data)
bpy.context.scene.collection.objects.link(foreign_object)
foreign_image = bpy.data.images.new(
    geonodes.HEIGHTMAP_IMAGE_NAME, 8, 8, alpha=True, float_buffer=True
)
foreign_group = bpy.data.node_groups.new(
    geonodes.GEONODE_GROUP_NAME, "GeometryNodeTree"
)

props = bpy.context.scene.dla_properties
props.resolution = 64
props.particle_count = 100
props.stickiness = 0.6

result = bpy.ops.dla.generate_terrain("EXEC_DEFAULT")
assert result == {"FINISHED"}, result

terrain = props.terrain_object
heightmap = props.heightmap_image
assert terrain is not None and terrain.type == "MESH"
assert terrain != foreign_object
assert image_utils.is_owned_image(heightmap)
assert heightmap != foreign_image
assert tuple(heightmap.size) == (64, 64)
assert bpy.data.objects.get(geonodes.PLANE_OBJECT_NAME) == foreign_object
assert bpy.data.images.get(geonodes.HEIGHTMAP_IMAGE_NAME) == foreign_image
assert bpy.data.node_groups.get(geonodes.GEONODE_GROUP_NAME) == foreign_group

modifier = next(mod for mod in terrain.modifiers if mod.get(geonodes.OWNER_KEY))
node_group = modifier.node_group
identifiers = geonodes.validate_node_group(node_group)
assert modifier[identifiers["huge_blur"]] == 500
assert geonodes.assigned_heightmap(node_group) == heightmap

uv_layer = terrain.data.uv_layers.get(geonodes.UV_MAP_NAME)
assert uv_layer is not None
assert {tuple(round(value, 4) for value in item.uv) for item in uv_layer.data} == {
    (0.0, 0.0),
    (1.0, 0.0),
    (1.0, 1.0),
    (0.0, 1.0),
}
material = next(mat for mat in terrain.data.materials if mat.get(geonodes.OWNER_KEY))
material_nodes = material.node_tree.nodes
image_node = material_nodes[geonodes.MATERIAL_IMAGE_NODE_NAME]
shader_node = material_nodes[geonodes.MATERIAL_SHADER_NODE_NAME]
output_node = material_nodes[geonodes.MATERIAL_OUTPUT_NODE_NAME]
assert image_node.image == heightmap
assert shader_node.inputs["Base Color"].links[0].from_node == image_node
assert output_node.inputs["Surface"].links[0].from_node == shader_node

# Simulate the broken graph reported from v2.0.0 so regeneration must adopt and
# repair it instead of leaving Image Color connected directly to Surface.
del material[geonodes.OWNER_KEY]
for link in tuple(shader_node.inputs["Base Color"].links):
    material.node_tree.links.remove(link)
for link in tuple(output_node.inputs["Surface"].links):
    material.node_tree.links.remove(link)
material.node_tree.links.new(image_node.outputs["Color"], output_node.inputs["Surface"])

terrain_pointer = terrain.as_pointer()
image_pointer = heightmap.as_pointer()
modifier_name = modifier.name

props.resolution = 128
terrain.data.uv_layers.remove(uv_layer)
assert terrain.data.uv_layers.get(geonodes.UV_MAP_NAME) is None
result = bpy.ops.dla.generate_terrain("EXEC_DEFAULT")
assert result == {"FINISHED"}, result
assert props.terrain_object.as_pointer() == terrain_pointer
assert props.heightmap_image.as_pointer() == image_pointer
assert tuple(props.heightmap_image.size) == (128, 128)
assert props.terrain_object.modifiers.get(modifier_name) is not None
assert terrain.data.uv_layers.get(geonodes.UV_MAP_NAME) is not None

material = next(mat for mat in terrain.data.materials if mat.get(geonodes.OWNER_KEY))
material_nodes = material.node_tree.nodes
image_node = material_nodes[geonodes.MATERIAL_IMAGE_NODE_NAME]
shader_node = material_nodes[geonodes.MATERIAL_SHADER_NODE_NAME]
output_node = material_nodes[geonodes.MATERIAL_OUTPUT_NODE_NAME]
assert shader_node.inputs["Base Color"].links[0].from_node == image_node
assert output_node.inputs["Surface"].links[0].from_node == shader_node

bpy.context.scene.blur_properties.subdivision_level = 5
depsgraph = bpy.context.evaluated_depsgraph_get()
depsgraph.update()
evaluated_terrain = terrain.evaluated_get(depsgraph)
evaluated_mesh = evaluated_terrain.to_mesh()
z_values = [vertex.co.z for vertex in evaluated_mesh.vertices]
assert max(z_values) - min(z_values) > 0.001
evaluated_terrain.to_mesh_clear()

bpy.context.view_layer.objects.active = props.terrain_object
props.terrain_object.select_set(True)
bpy.ops.object.mode_set(mode="EDIT")
assert not bpy.ops.dla.generate_terrain.poll()
bpy.ops.object.mode_set(mode="OBJECT")

pixel_sum = sum(list(props.heightmap_image.pixels)[0::4])
assert pixel_sum > 0.0
assert props.heightmap_image.packed_file is not None

bpy.ops.wm.save_as_mainfile(filepath=output_path)
print(
    "SMOKE_OK",
    bpy.app.version_string,
    "NUMBA",
    addon.operators.dla_core.HAVE_NUMBA,
    "PIXEL_SUM",
    pixel_sum,
)
