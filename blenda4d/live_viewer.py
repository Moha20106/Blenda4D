# SPDX-License-Identifier: GPL-3.0-or-later
"""A floating rendered viewport that follows the main view or looks through a local camera."""
import bpy

# Keep identities only. A screen, area or camera may disappear between two timer calls.
_target = None
_source = None
_follow = True
_last = None
_VIEW = ("view_location", "view_rotation", "view_distance", "view_perspective",
         "view_camera_zoom", "view_camera_offset")


def owns(window):
    if _target is None or not window or window.as_pointer() != _target[0]:
        return False
    areas = window.screen.areas
    return (len(areas) == 1 and areas[0].type == "VIEW_3D"
            and areas[0].as_pointer() == _target[1])


def _window():
    wm = bpy.context.window_manager
    return next((w for w in wm.windows if owns(w)), None) if wm else None


def _snapshot(space):
    r = space.region_3d
    return (space.lens, space.clip_start, space.clip_end, space.camera.as_pointer() if space.camera else 0,
            tuple(r.view_location), tuple(r.view_rotation), r.view_distance, r.view_perspective,
            r.view_camera_zoom, tuple(r.view_camera_offset))


def _copy_view(src, dst):
    dst.use_local_camera = True
    dst.lock_camera = False
    for name in ("lens", "clip_start", "clip_end", "camera"):
        setattr(dst, name, getattr(src, name))
    for name in _VIEW:
        setattr(dst.region_3d, name, getattr(src.region_3d, name))


def _camera(space, camera):
    if not camera or camera.type != "CAMERA":
        return False
    space.use_local_camera = True
    space.lock_camera = False
    space.camera = camera
    space.region_3d.view_perspective = "CAMERA"
    return True


def _forget(*_args):
    global _target, _source, _last, _follow
    _target = _source = _last = None
    _follow = True


def _sync():
    global _last
    win = _window()
    if not win:
        _forget()
        return None
    area = win.screen.areas[0]
    dst = area.spaces.active
    if not _follow or dst.shading.type != "RENDERED":
        return 0.15
    main = next((w for w in bpy.context.window_manager.windows if w.as_pointer() == _source[0]), None)
    if not main or main.scene != win.scene:
        return 0.25
    src = next((a.spaces.active for a in main.screen.areas
                if a.type == "VIEW_3D" and a.as_pointer() == _source[1]), None)
    if not src or not src.region_3d or not dst.region_3d:
        return 0.25
    state = _snapshot(src)
    if state != _last:
        _copy_view(src, dst)
        _last = state
        area.tag_redraw()
    return 0.04


class BLENDA4D_OT_live_viewer(bpy.types.Operator):
    bl_idname = "blenda4d.live_viewer"
    bl_label = "Render Viewer (Live)"
    bl_description = "Follow the main view in a floating rendered preview"

    @classmethod
    def poll(cls, context):
        return not bpy.app.background and context.window is not None and not owns(context.window)

    def execute(self, context):
        global _target, _source, _last, _follow
        from . import topbar
        area, region, src = topbar.main_view(context)
        if not region or not src.region_3d:
            self.report({"WARNING"}, "Open the View tab first")
            return {"CANCELLED"}
        main = context.window
        wm = context.window_manager
        win = _window()
        if win and win.scene != main.scene:
            self.report({"WARNING"}, "Close the live preview of the other scene first")
            return {"CANCELLED"}
        if not win:
            before = {w.as_pointer() for w in wm.windows}
            with context.temp_override(window=main, area=area, region=region):
                bpy.ops.screen.drivers_editor_show("INVOKE_DEFAULT")
            win = next((w for w in wm.windows if w.as_pointer() not in before), None)
            if not win or len(win.screen.areas) != 1:
                self.report({"WARNING"}, "Could not open a separate preview window")
                return {"CANCELLED"}
            win.screen.areas[0].type = "VIEW_3D"
        preview = win.screen.areas[0]
        _target = (win.as_pointer(), preview.as_pointer())
        _source = (main.as_pointer(), area.as_pointer())
        _last, _follow = None, True
        dst = preview.spaces.active
        dst.overlay.show_overlays = False
        dst.show_gizmo = False
        dst.show_region_toolbar = dst.show_region_ui = dst.show_region_tool_header = False
        dst.show_region_header = True
        dst.shading.use_scene_world_render = True
        dst.shading.use_scene_lights_render = True
        dst.shading.use_compositor = "ALWAYS"
        dst.shading.type = "RENDERED"
        if not bpy.app.timers.is_registered(_sync):
            bpy.app.timers.register(_sync, first_interval=0.08)
        preview.tag_redraw()
        return {"FINISHED"}


class BLENDA4D_OT_live_control(bpy.types.Operator):
    bl_idname = "blenda4d.live_control"
    bl_label = "Live Preview"
    actions = [
        ("PLAY", "Pause or resume", "Switch between solid and rendered shading"),
        ("FOLLOW", "Follow", "Link or unlink view navigation"),
        ("REFRESH", "Refresh", "Restart the rendered preview"),
        ("CAMERA", "Camera", "Use this camera only in the preview")]
    action: bpy.props.EnumProperty(items=actions)
    camera: bpy.props.StringProperty()

    @classmethod
    def poll(cls, context):
        return owns(context.window) and context.area == context.window.screen.areas[0]

    @classmethod
    def description(cls, context, properties):
        return next(tip for key, _, tip in cls.actions if key == properties.action)

    def execute(self, context):
        global _follow, _last
        space = context.space_data
        if self.action == "FOLLOW":
            _follow = not _follow
        elif self.action == "CAMERA":
            if not _camera(space, context.scene.objects.get(self.camera)):
                self.report({"WARNING"}, "Camera unavailable")
                return {"CANCELLED"}
            _follow = False
        elif self.action == "PLAY":
            space.shading.type = "SOLID" if space.shading.type == "RENDERED" else "RENDERED"
        elif self.action == "REFRESH":
            space.shading.type = "SOLID"
            space.shading.type = "RENDERED"
        _last = None
        context.area.tag_redraw()
        return {"FINISHED"}


class BLENDA4D_MT_live_cameras(bpy.types.Menu):
    bl_label = "Camera"

    def draw(self, context):
        cameras = [ob for ob in context.scene.objects if ob.type == "CAMERA"]
        if not cameras:
            self.layout.label(text="No cameras in this scene")
        for ob in cameras:
            op = self.layout.operator("blenda4d.live_control", text=ob.name, icon="CAMERA_DATA", translate=False)
            op.action, op.camera = "CAMERA", ob.name


def draw_header(layout, context):
    sp = context.space_data
    live = sp.shading.type == "RENDERED"
    row = layout.row(align=True)
    row.operator("blenda4d.live_control", text="Pause" if live else "Resume",
                 icon="PAUSE" if live else "PLAY").action = "PLAY"
    row.operator("blenda4d.live_control", text="", icon="FILE_REFRESH").action = "REFRESH"
    row.operator("blenda4d.live_control", text="Follow", depress=_follow,
                 icon="LINKED" if _follow else "UNLINKED").action = "FOLLOW"
    row.menu("BLENDA4D_MT_live_cameras", icon="CAMERA_DATA")
    layout.separator_spacer()
    layout.prop(sp.shading, "use_compositor", text="FX")
    layout.prop(sp.overlay, "show_overlays", text="", icon="OVERLAY")


_CLASSES = (BLENDA4D_OT_live_viewer, BLENDA4D_OT_live_control, BLENDA4D_MT_live_cameras)


@bpy.app.handlers.persistent
def _before_load(*_args):
    _forget()


def register():
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    bpy.app.handlers.load_pre.append(_before_load)


def unregister():
    if _before_load in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(_before_load)
    if bpy.app.timers.is_registered(_sync):
        bpy.app.timers.unregister(_sync)
    win = _window()
    _forget()
    if win:
        with bpy.context.temp_override(window=win):
            bpy.ops.wm.window_close()
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
