from . import addon_ui, geonodes, operators, properties


__version__ = "2.0.0"


def register():
    properties.register()
    operators.register()
    geonodes.register()
    addon_ui.register()


def unregister():
    addon_ui.unregister()
    geonodes.unregister()
    operators.unregister()
    properties.unregister()
