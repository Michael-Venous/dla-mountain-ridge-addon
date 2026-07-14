import bpy
from bpy.props import StringProperty
from bpy.types import Operator

from . import dla_core, geonodes, image_utils


class GENERATE_OT_dla_terrain(Operator):
    bl_idname = "dla.generate_terrain"
    bl_label = "Generate DLA Terrain"
    bl_description = "Run DLA simulation, create a heightmap, and set up Geometry Nodes"
    bl_options = {"REGISTER", "UNDO"}

    image_name: StringProperty(default=geonodes.HEIGHTMAP_IMAGE_NAME)

    _state = None
    _timer = None

    @classmethod
    def poll(cls, context):
        return context.scene is not None and context.mode == "OBJECT"

    @classmethod
    def description(cls, _context, _properties):
        if dla_core.HAVE_NUMBA:
            return "Generate accelerated DLA terrain; press Esc to cancel"
        return "Generate DLA terrain with the slower Python fallback; press Esc to cancel"

    def _new_state(self, context):
        props = context.scene.dla_properties
        return dla_core.DLAState(
            width=props.resolution,
            height=props.resolution,
            num_particles=props.particle_count,
            stickiness=props.stickiness,
        )

    def _batch_size(self):
        return 10000 if dla_core.HAVE_NUMBA else 250

    def _cleanup_modal(self, context):
        if self._timer is not None:
            context.window_manager.event_timer_remove(self._timer)
            self._timer = None
        context.window_manager.progress_end()
        self._state = None

    def _commit_result(self, context, grid):
        scene = context.scene
        props = scene.dla_properties
        plane, _modifier, node_group = geonodes.ensure_terrain_setup(
            scene, context.collection
        )

        existing_image = props.heightmap_image
        if not image_utils.is_owned_image(existing_image):
            assigned_image = geonodes.assigned_heightmap(node_group)
            existing_image = (
                assigned_image
                if image_utils.is_owned_image(assigned_image)
                else None
            )

        image = image_utils.create_heightmap_from_array(
            self.image_name,
            grid,
            normalize=False,
            existing=existing_image,
        )
        props.heightmap_image = image
        geonodes.assign_heightmap_to_node_group(node_group, image)
        geonodes.assign_heightmap_to_material(plane, image)

        for selected in tuple(context.selected_objects):
            selected.select_set(False)
        plane.hide_set(False)
        plane.select_set(True)
        context.view_layer.objects.active = plane

    def execute(self, context):
        if not dla_core.HAVE_NUMBA:
            self.report(
                {"WARNING"},
                f"Numba acceleration unavailable; using Python fallback: "
                f"{dla_core.NUMBA_ERROR}",
            )

        try:
            state = self._new_state(context)
            while not state.advance(self._batch_size()):
                pass
            self._commit_result(context, state.result())
        except Exception as exc:
            self.report({"ERROR"}, f"DLA generation failed: {exc}")
            return {"CANCELLED"}

        self.report({"INFO"}, "DLA terrain successfully generated")
        return {"FINISHED"}

    def invoke(self, context, _event):
        if context.window is None:
            return self.execute(context)

        if not dla_core.HAVE_NUMBA:
            self.report(
                {"WARNING"},
                f"Numba acceleration unavailable; using Python fallback: "
                f"{dla_core.NUMBA_ERROR}",
            )

        try:
            self._state = self._new_state(context)
        except Exception as exc:
            self.report({"ERROR"}, f"Cannot start DLA generation: {exc}")
            return {"CANCELLED"}

        context.window_manager.progress_begin(0, self._state.num_particles)
        self._timer = context.window_manager.event_timer_add(
            0.01, window=context.window
        )
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def modal(self, context, event):
        if event.type == "ESC":
            self._cleanup_modal(context)
            self.report({"INFO"}, "DLA generation cancelled")
            return {"CANCELLED"}

        if event.type != "TIMER":
            return {"PASS_THROUGH"}

        try:
            done = self._state.advance(self._batch_size())
            context.window_manager.progress_update(
                self._state.completed_attempts
            )
            if not done:
                return {"RUNNING_MODAL"}

            grid = self._state.result()
            self._cleanup_modal(context)
            self._commit_result(context, grid)
        except Exception as exc:
            self._cleanup_modal(context)
            self.report({"ERROR"}, f"DLA generation failed: {exc}")
            return {"CANCELLED"}

        self.report({"INFO"}, "DLA terrain successfully generated")
        return {"FINISHED"}

    def cancel(self, context):
        if self._state is not None or self._timer is not None:
            self._cleanup_modal(context)


CLASSES = (GENERATE_OT_dla_terrain,)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
