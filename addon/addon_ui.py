import bpy
from bpy.props import BoolProperty
from bpy.types import Panel

from . import dla_core, geonodes


class VIEW3D_PT_dla_terrain(Panel):
    """Main panel for the DLA Terrain add-on."""

    bl_label = "DLA Terrain"
    bl_idname = "VIEW3D_PT_dla_terrain"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "DLA Terrain"
    bl_context = "objectmode"

    def draw(self, context):
        layout = self.layout
        scene = context.scene

        if not dla_core.HAVE_NUMBA:
            box = layout.box()
            box.alert = True
            box.label(text="Acceleration unavailable", icon="ERROR")
            error_snippet = dla_core.NUMBA_ERROR.split("\n")[-1][:80]
            if error_snippet:
                box.label(text=error_snippet)
            box.label(text="Using the slower Python fallback")
            layout.separator()

        box = layout.box()
        box.label(text="Generation", icon="MODIFIER")

        active_terrain = geonodes.selected_terrain(context)
        if active_terrain is not None:
            box.label(text=f"Editing: {active_terrain.name}", icon="OBJECT_DATA")
        else:
            box.label(text="Select a DLA terrain to edit", icon="INFO")

        column = box.column(align=True)
        column.prop(scene.dla_properties, "resolution")
        column.prop(scene.dla_properties, "particle_count")
        column.prop(scene.dla_properties, "stickiness")
        column.separator()
        column.operator_context = "INVOKE_DEFAULT"
        column.operator("dla.generate_terrain", icon="PARTICLE_DATA")

        box = layout.box()
        row = box.row(align=True)
        box.enabled = active_terrain is not None
        row.prop(
            scene,
            "show_dla_advanced",
            icon="TRIA_DOWN" if scene.show_dla_advanced else "TRIA_RIGHT",
            icon_only=True,
            emboss=False,
        )
        row.label(text="Live Tweaks (Advanced)", icon="SETTINGS")

        if scene.show_dla_advanced:
            column = box.column(align=True)
            column.label(text="Blur Iterations:")
            column.prop(scene.blur_properties, "blur_iterations_1", slider=True)
            column.prop(scene.blur_properties, "blur_iterations_2", slider=True)
            column.prop(scene.blur_properties, "blur_iterations_3", slider=True)
            column.prop(scene.blur_properties, "blur_iterations_4", slider=True)

            column.separator()
            column.label(text="Height Multipliers:")
            column.prop(scene.blur_properties, "height_multiplier_1", slider=True)
            column.prop(scene.blur_properties, "height_multiplier_2", slider=True)
            column.prop(scene.blur_properties, "height_multiplier_3", slider=True)
            column.prop(scene.blur_properties, "height_multiplier_4", slider=True)
            column.prop(scene.blur_properties, "final_multiplier", slider=True)

            column.separator()
            column.label(text="Geometry:")
            column.prop(scene.blur_properties, "subdivision_level", slider=True)


CLASSES = (VIEW3D_PT_dla_terrain,)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.show_dla_advanced = BoolProperty(
        name="Show Advanced",
        description="Expand or collapse the live tweaks section",
        default=False,
    )


def unregister():
    del bpy.types.Scene.show_dla_advanced
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
