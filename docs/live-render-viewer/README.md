<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
# Render Viewer (Live)

Keep the main view in Solid while a second window previews the scene in Rendered shading. This uses a 3D viewport. The existing Render Viewer still handles completed renders and history.

## Try it

1. Use a separate Blender 5.2 or later profile with this Blenda 4D branch enabled. Open a copy of a lit scene and switch to the View tab.
2. Choose **Render → Render Viewer (Live)**. Move the new window to a second screen if desired. Opening the command again reconnects the existing preview to the largest main viewport.
3. Orbit, pan and zoom in the main view. Change a light or material and check the preview. The windows may have different aspect ratios.
4. Turn **Follow** off for independent navigation. Choose **Camera** to look through a camera in the preview only. Turn **Follow** back on to match the main view.
5. **Pause** changes the preview to Solid. **Resume** returns to Rendered. **Refresh** restarts rendered shading. **FX** controls preview use of the existing compositor.
6. Close the floating window to stop previewing. If the source area was replaced during a layout change, reopen the command from the View tab.

No keyboard shortcut, new light, compositor node or output change is added. All icons come from Blender. The separate lighting and effect creation tools in the original prototype are outside this change.

## Review

From the repository root, using a disposable configuration, run

    blender -b --factory-startup --python-exit-code 1 --python tools/tests/live_viewer_engine.py

This exercises view transfer, local camera isolation and registration. It cannot test a floating window. In both Classic and Modern, check the actual menu, window and controls with a cube selected and deselected in Solid and Rendered. Inspect the Object and Attribute Managers, verify the original Render Viewer still works, then close, reopen and switch Blenda mode off and on. Check for any leftover window or timer.
