# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with blender -b --factory-startup --python-exit-code 1 --python tools/tests/live_viewer_engine.py"""
import importlib.util
from pathlib import Path

import bpy

path = Path(__file__).resolve().parents[2] / "blenda4d" / "live_viewer.py"
spec = importlib.util.spec_from_file_location("live_viewer", path)
viewer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(viewer)
scene = bpy.context.scene
original = scene.camera
spaces = [a.spaces.active for s in bpy.data.screens for a in s.areas if a.type == "VIEW_3D"]
src, dst = spaces[:2]
viewer.register()
try:
    assert viewer._before_load in bpy.app.handlers.load_pre
    assert not bpy.ops.blenda4d.live_viewer.poll()
    assert viewer._sync() is None
    src.lens = 47
    src.clip_start, src.clip_end = 0.2, 460
    src.region_3d.view_location = (4, 5, -3)
    src.region_3d.view_distance = 8
    src.region_3d.view_camera_zoom = 11
    src.region_3d.view_camera_offset = (0.1, -0.2)
    for perspective in ("PERSP", "ORTHO", "CAMERA"):
        src.region_3d.view_perspective = perspective
        viewer._copy_view(src, dst)
        assert viewer._snapshot(src) == viewer._snapshot(dst), perspective
    assert not viewer._camera(dst, None)
    assert not viewer._camera(dst, bpy.data.objects["Cube"])
    other = original.copy()
    scene.collection.objects.link(other)
    assert viewer._camera(dst, other)
    assert dst.camera == other and dst.use_local_camera and not dst.lock_camera
    assert scene.camera == original and src.camera != other
    bpy.data.objects.remove(other, do_unlink=True)
    viewer._copy_view(src, dst)
    assert scene.camera == original
    viewer._before_load()
    assert not viewer.owns(bpy.context.window)
finally:
    viewer.unregister()
assert viewer._before_load not in bpy.app.handlers.load_pre
assert not bpy.app.timers.is_registered(viewer._sync)
viewer.register()
viewer.unregister()
print("Live viewer engine PASS")
