# SPDX-License-Identifier: GPL-3.0-or-later
bl_info={"name":"Dome Light and Floating Render Viewer for Blenda 4D","author":"Local","version":(1,0,0),"blender":(5,2,0),"category":"3D View"}
import sys,bpy,math
from importlib import import_module
patch=[]
floating=None
source=None
follow=True
last=None
dirty=True
@bpy.app.handlers.persistent
def changed(*args):
    global dirty
    dirty=True
def sync():
    global last,dirty,floating
    windows=bpy.context.window_manager.windows
    w=next((i for i in windows if i.as_pointer()==floating),None)
    if not w or len(w.screen.areas)!=1 or w.screen.areas[0].type!='VIEW_3D':
        floating=None
        return None
    a=w.screen.areas[0]
    dst=a.spaces.active
    if dst.shading.type!='RENDERED':return .12
    main=next((i for i in windows if i.as_pointer()==source[0]),None)
    if main and main.scene==w.scene and follow:
        areas=[i for i in main.screen.areas if i.type=='VIEW_3D']
        area=next((i for i in areas if i.as_pointer()==source[1]),None) or max(areas,key=lambda i:i.width*i.height,default=None)
        if area:
            src=area.spaces.active
            r=src.region_3d
            sig=(tuple(r.view_location),tuple(r.view_rotation),r.view_distance,r.view_perspective,r.view_camera_zoom,tuple(r.view_camera_offset),src.lens,src.clip_start,src.clip_end,src.camera)
            if last!=sig:
                dst.use_local_camera=True
                for k in ('lens','clip_start','clip_end','camera'):setattr(dst,k,getattr(src,k))
                for k in ('view_location','view_rotation','view_distance','view_perspective','view_camera_zoom','view_camera_offset'):
                    setattr(dst.region_3d,k,getattr(r,k))
                last=sig
                dirty=True
    if dirty:
        a.tag_redraw()
        dirty=False
    return .04
def module(name):
    return import_module(next(k for k in tuple(sys.modules) if k.endswith('.blenda4d.toolcol')).rsplit('.',1)[0]+'.'+name)
class DL_OT_sky(bpy.types.Operator):
    bl_idname='dlrv.sky'
    bl_label='Dome Light'
    bl_options={'UNDO'}
    def execute(self,context):
        sky=module('sky')
        sc=context.scene
        ob=sky.find(sc)
        if ob is None:
            if sc.world and sc.world!=sc.b4d_sky_world:
                sc.world.use_fake_user=True
            ob=sky.create_sky(context)
        if ob.name in context.view_layer.objects:
            for other in context.selected_objects:other.select_set(False)
            ob.select_set(True)
            context.view_layer.objects.active=ob
        return {'FINISHED'}
class DL_OT_view(bpy.types.Operator):
    bl_idname='dlrv.view'
    bl_label='Floating Render Viewer'
    def execute(self,context):
        global floating,source,follow,last
        wm=context.window_manager
        old={w.as_pointer() for w in wm.windows}
        existing=next((w for w in wm.windows if w.as_pointer()==floating and len(w.screen.areas)==1 and w.screen.areas[0].type=='VIEW_3D'),None)
        src=context.space_data
        if src.type!='VIEW_3D':return {'CANCELLED'}
        origin_view=(context.window.as_pointer(),context.area.as_pointer())
        if existing:
            win=existing
        else:
            bpy.ops.screen.drivers_editor_show('INVOKE_DEFAULT')
            win=next((w for w in wm.windows if w.as_pointer() not in old),None)
            if not win:return {'CANCELLED'}
            floating=win.as_pointer()
        source=origin_view
        follow=True
        last=None
        if not bpy.app.timers.is_registered(sync):bpy.app.timers.register(sync,first_interval=.08)
        area=win.screen.areas[0]
        area.type='VIEW_3D'
        dst=area.spaces.active
        for k in ('lens','clip_start','clip_end','camera'):setattr(dst,k,getattr(src,k))
        for k in ('view_location','view_rotation','view_distance','view_perspective','view_camera_zoom','view_camera_offset'):
            setattr(dst.region_3d,k,getattr(src.region_3d,k))
        dst.overlay.show_overlays=False
        dst.show_gizmo=False
        dst.show_region_toolbar=False
        dst.show_region_ui=False
        dst.show_region_header=True
        dst.shading.use_compositor="ALWAYS"
        dst.shading.use_scene_world_render=True
        dst.shading.use_scene_lights_render=True
        dst.shading.type='RENDERED'
        area.tag_redraw()
        return {'FINISHED'}
FX=('Bloom','Ghosts','Streaks')
def node(sc,key):
    tree=sc.compositing_node_group
    return next((n for n in tree.nodes if n.get("dlrv")==key),None) if tree else None
class DL_OT_fx(bpy.types.Operator):
    bl_idname='dlrv.effect'
    bl_label='Toggle effect for live and final render'
    bl_options={'UNDO'}
    key:bpy.props.StringProperty()
    def execute(self,context):
        sc=context.scene
        key=self.key
        if key not in FX:return {'CANCELLED'}
        n=node(sc,key)
        if n:
            n.mute=not n.mute
        else:
            old=sc.compositing_node_group
            if old:
                out=next((i for i in old.nodes if i.type=='GROUP_OUTPUT' and i.is_active_output),None)
                if not out or not out.inputs or out.inputs[0].type!='RGBA' or not out.inputs[0].is_linked:
                    self.report({'WARNING'},'Connect the compositor Image output first')
                    return {'CANCELLED'}
                tree=old.copy() if old.users>1 or old.library else old
                out=tree.nodes[out.name]
                src=out.inputs[0].links[0].from_socket
            else:
                tree=bpy.data.node_groups.new('Live Render FX','CompositorNodeTree')
                tree.interface.new_socket('Image',in_out='OUTPUT',socket_type='NodeSocketColor')
                rl=tree.nodes.new('CompositorNodeRLayers')
                rl.scene=sc
                src=rl.outputs['Image']
                out=tree.nodes.new('NodeGroupOutput')
                out.location.x=320
            n=tree.nodes.new('CompositorNodeGlare')
            try:
                n.inputs['Type'].default_value=key
                n.inputs['Quality'].default_value='High'
                n.inputs['Threshold'].default_value=.8
                n.inputs['Strength'].default_value=1
            except Exception as e:
                tree.nodes.remove(n)
                if tree!=old:bpy.data.node_groups.remove(tree)
                self.report({'ERROR'},str(e))
                return {'CANCELLED'}
            n['dlrv']=key
            n.label='Live Render | '+key
            n.location=out.location.copy()
            out.location.x+=300
            tree.links.new(src,n.inputs['Image'])
            tree.links.new(n.outputs['Image'],out.inputs[0])
            if tree!=old:sc.compositing_node_group=tree
        if not n.mute:
            if hasattr(sc.render,'use_compositing'):sc.render.use_compositing=True
            context.space_data.shading.use_compositor='ALWAYS'
        return {'FINISHED'}
class DL_PT_display(bpy.types.Panel):
    bl_space_type='VIEW_3D'
    bl_region_type='HEADER'
    bl_label='Display and Final Render'
    bl_idname='DL_PT_display'
    bl_ui_units_x=17
    def draw(self,c):
        l=self.layout
        sc=c.scene
        l.label(text='Color Controls  /  Scene + Final',icon='COLOR')
        for k in ('view_transform','look','exposure','gamma'):l.prop(sc.view_settings,k)
        l.separator()
        l.prop(c.space_data.shading,'use_compositor',text='Preview FX')
        if hasattr(sc.render,'use_compositing'):l.prop(sc.render,'use_compositing',text='Composite final render')
        for key in FX:
            n=node(sc,key)
            on=bool(n and not n.mute)
            b=l.box()
            b.operator('dlrv.effect',text='Flare (Ghosts)' if key=='Ghosts' else key,icon='CHECKBOX_HLT' if on else 'CHECKBOX_DEHLT',depress=on).key=key
            if on:
                for k in ('Strength','Threshold','Size','Streaks','Streaks Angle','Iterations','Color Modulation'):
                    inp=n.inputs.get(k)
                    if inp and inp.enabled and not inp.is_linked:b.prop(inp,'default_value',text=k)
class DL_OT_cmd(bpy.types.Operator):
    bl_idname='dlrv.cmd'
    bl_label='Render View'
    action:bpy.props.StringProperty()
    @classmethod
    def description(cls,context,properties):return properties.action
    def execute(self,context):
        global follow,last,dirty
        a=self.action
        if a=='Follow viewport':
            follow=not follow
            last=None
        if a=='Match main view':
            follow=True
            last=None
        if a=='Scene Camera' or a.startswith('Camera: '):follow=False
        if a in ('Start','Refresh'):last=None
        dirty=True
        sp=context.space_data
        r=next(i for i in context.area.regions if i.type=='WINDOW')
        with context.temp_override(region=r):
            if a=='Stop':sp.shading.type='SOLID'
            elif a=='Start':sp.shading.type='RENDERED'
            elif a=='Refresh':
                sp.shading.type='SOLID'
                sp.shading.type='RENDERED'
                context.scene.update_tag()
            elif a=='Match main view':
                for w in context.window_manager.windows:
                    if w==context.window:continue
                    src=next((i.spaces.active for i in w.screen.areas if i.type=='VIEW_3D'),None)
                    if src:
                        sp.lens=src.lens
                        sp.camera=src.camera
                        for k in ('view_location','view_rotation','view_distance','view_perspective','view_camera_zoom','view_camera_offset'):
                            setattr(sp.region_3d,k,getattr(src.region_3d,k))
                        break
            elif a=='Frame selected':bpy.ops.view3d.view_selected()
            elif a=='Fit':bpy.ops.view3d.view_all()
            elif a=='Clear region':bpy.ops.view3d.clear_render_border()
            elif a=='Region':bpy.ops.view3d.render_border('INVOKE_DEFAULT')
            elif a=='Save preview PNG':bpy.ops.screen.screenshot_area('INVOKE_DEFAULT')
            elif a=='Scene Camera':
                if not context.scene.camera:
                    self.report({'WARNING'},'No active camera')
                    return {'CANCELLED'}
                sp.camera=context.scene.camera
                sp.region_3d.view_perspective='CAMERA'
            elif a.startswith('Camera: '):
                cam=context.scene.objects.get(a[8:])
                if cam:
                    sp.use_local_camera=True
                    sp.camera=cam
                    sp.region_3d.view_perspective='CAMERA'
            elif a=='Zoom in':bpy.ops.view3d.zoom(delta=1)
            elif a=='Zoom out':bpy.ops.view3d.zoom(delta=-1)
        context.area.tag_redraw()
        return {'FINISHED'}
def cmd(l,a,ico='NONE',txt=None):
    l.operator('dlrv.cmd',text=a if txt is None else txt,icon=ico).action=a
class DL_MT_camera(bpy.types.Menu):
    bl_label='Camera'
    def draw(self,c):
        cmd(self.layout,'Match main view')
        cmd(self.layout,'Scene Camera')
        for ob in c.scene.objects:
            if ob.type=='CAMERA':cmd(self.layout,'Camera: '+ob.name,'CAMERA_DATA',ob.name)
class DL_MT_file(bpy.types.Menu):
    bl_label='File'
    def draw(self,c):
        l=self.layout
        l.operator_context='INVOKE_DEFAULT'
        l.operator('render.render',text='Render active scene camera',icon='RENDER_STILL')
        cmd(l,'Save preview PNG','IMAGE_DATA')
        l.operator('blenda4d.render_viewer',text='Open Blenda Render Viewer')
class DL_MT_view(bpy.types.Menu):
    bl_label='View'
    def draw(self,c):
        l=self.layout
        cmd(l,'Follow viewport','CHECKBOX_HLT' if follow else 'CHECKBOX_DEHLT')
        for a in ('Start','Stop','Refresh','Match main view','Fit','Frame selected','Zoom in','Zoom out','Region','Clear region'):cmd(l,a)
        l.prop(c.space_data.overlay,'show_overlays')
        l.prop(c.space_data,'show_gizmo')
        l.prop(c.space_data.shading,'use_scene_lights_render')
        l.prop(c.space_data.shading,'use_scene_world_render')
def header(l,c):
    sp=c.space_data
    live=sp.shading.type=='RENDERED'
    l.menu('DL_MT_file')
    l.menu('DL_MT_view')
    l.popover(panel='DL_PT_display',text='Preferences')
    r=l.row(align=True)
    r.operator_context='INVOKE_DEFAULT'
    r.operator('render.render',text='',icon='RENDER_STILL')
    cmd(r,'Stop' if live else 'Start','PAUSE' if live else 'PLAY','Live' if live else 'Start')
    cmd(r,'Refresh','FILE_REFRESH','')
    cmd(r,'Follow viewport','LINKED' if follow else 'UNLINKED','')
    if live:
        sub=r.row(align=True);sub.ui_units_x=5
        if c.scene.render.engine=='CYCLES' and hasattr(sp.shading,'cycles'):
            sub.prop(sp.shading.cycles,'render_pass',text='')
        else:sub.prop(sp.shading,'render_pass',text='')
    cmd(r,'Region','SELECT_SET','')
    cmd(r,'Clear region','X','')
    r.menu('DL_MT_camera',icon='CAMERA_DATA')
    cmd(r,'Save preview PNG','IMAGE_DATA','')
    l.separator_spacer()
    r=l.row(align=True)
    cmd(r,'Zoom out','ZOOM_OUT','')
    cmd(r,'Zoom in','ZOOM_IN','')
    cmd(r,'Frame selected','ZOOM_SELECTED','Fit Selection')
    r.popover(panel='DL_PT_display',text='FX',icon='PREFERENCES')

def integrate():
    try:t=module('toolcol')
    except StopIteration:return 1.0
    m=module('modeltools')
    oi,od,ou=t._items,t._draw_icon,m.use
    def items(window=None):
        out=list(oi(window))
        if bpy.context.mode=='OBJECT' and any(i and i.get('tool')=='builtin.cursor' for i in out):
            for key,label in [('dl_sky','Dome Light'),('dl_view','Render Viewer (Live)')]:
                e=('dlrv',key,'',label)
                out.append(dict(tool=None,entry=e,members=[e],label=label,icon=key))
        return out
    def icon(name,x,y,size,alpha=1):
        if name not in ('dl_sky','dl_view'):return od(name,x,y,size,alpha)
        import gpu
        from gpu_extras.batch import batch_for_shader
        sh=gpu.shader.from_builtin('UNIFORM_COLOR')
        def draw(pts,color):
            sh.bind()
            sh.uniform_float('color',(*color,alpha))
            batch_for_shader(sh,'TRIS',{'pos':[(x+a*size/24,y+b*size/24) for a,b in pts]}).draw(sh)
        pts=[]
        def line(a,b,c,d,w):
            l=math.hypot(c-a,d-b)
            if l<1e-8:return
            u,v=(b-d)*w/l,(c-a)*w/l
            p,q,r,s=(a+u,b+v),(a-u,b-v),(c-u,d-v),(c+u,d+v)
            pts.extend((p,q,r,p,r,s))
        if name=='dl_sky':
            for radius,w in [(10.8,.84),(5.1,.52)]:
                for j in range(48):
                    a=j*math.pi/24;b=a+math.pi/24
                    line(12+radius*math.cos(a),12+10.8*math.sin(a),12+radius*math.cos(b),12+10.8*math.sin(b),w)
            for h in (8,16):line(2,h,22,h,.54)
            draw(pts,(.77,.82,.98))
        else:
            for j in range(4):
                for k in range(6):
                    def pt(i):
                        a=(j+i/6)*math.pi/2
                        return (12+(8 if j in (0,3) else -8)+3*math.cos(a),12+(8 if j<2 else -8)+3*math.sin(a))
                    pts.extend([(12,12),pt(k),pt(k+1)])
                pts.extend([(12,12),pt(6),[(4,23),(1,4),(20,1),(23,20)][j]])
            draw(pts,(.71,.71,.71))
            draw([(10,6.8),(10,17.2),(18,12)],(.105,.105,.105))
    def use(context,entry):
        if entry[0]!='dlrv':return ou(context,entry)
        if context.mode!='OBJECT':return False
        if entry[1]=='dl_sky':
            bpy.ops.dlrv.sky('EXEC_DEFAULT',True)
            return True
        bpy.ops.dlrv.view('EXEC_DEFAULT')
        return False
    bars=module('bars')
    orig=bars.view_header
    def draw(self,context):
        if context.window.as_pointer()==floating:
            return header(self.layout,context)
        return orig(self,context)
    patch.append((bars,'view_header',orig,draw))
    original_columns=t.columns
    def columns(window):
        if window and window.as_pointer()==floating and len(window.screen.areas)==1:return []
        return original_columns(window)
    patch.extend([(t,'columns',original_columns,columns),(t,'_items',oi,items),(t,'_draw_icon',od,icon),(m,'use',ou,use)])
    for obj,key,old,new in patch:setattr(obj,key,new)
    for w in bpy.context.window_manager.windows:t._redraw(w)
extra=(DL_OT_fx,DL_OT_cmd,DL_PT_display,DL_MT_file,DL_MT_view,DL_MT_camera)
def register():
    for cls in extra:bpy.utils.register_class(cls)
    for cl in (DL_OT_sky,DL_OT_view):bpy.utils.register_class(cl)
    bpy.app.handlers.depsgraph_update_post.append(changed)
    bpy.app.timers.register(integrate,first_interval=1.1)
def unregister():
    if changed in bpy.app.handlers.depsgraph_update_post:bpy.app.handlers.depsgraph_update_post.remove(changed)
    if bpy.app.timers.is_registered(sync):bpy.app.timers.unregister(sync)
    if bpy.app.timers.is_registered(integrate):bpy.app.timers.unregister(integrate)
    for obj,key,old,new in patch:
        if getattr(obj,key)==new:setattr(obj,key,old)
    patch.clear()
    for cls in reversed(extra):bpy.utils.unregister_class(cls)
    for cl in (DL_OT_view,DL_OT_sky):bpy.utils.unregister_class(cl)

