bl_info={'name':'Area Light Update','version':(1,0,0),'blender':(5,2,0),'category':'Lighting','description':'Cycles Area Light contributions, light groups and shadow transparency. EXR export requires Live Render Viewer.'}
import bpy,sys,struct,traceback,numpy as np
from pathlib import Path
from datetime import datetime
def drive(data,prop,src,expr,paths,index=-1):
 d=data.driver_add(prop,index).driver
 d.type='SCRIPTED'
 for n,path in paths.items():
  var=d.variables.new();var.name=n;var.type='SINGLE_PROP'
  var.targets[0].id=src;var.targets[0].data_path=path
 d.expression=expr

def make(l):
 h=bpy.data.objects.new('AS6 Fill | '+l.name,l.data.copy())
 h.data.animation_data_clear()
 l.users_collection[0].objects.link(h)
 h.parent=l;h.hide_select=True;h.data.use_shadow=False;h.lightgroup=l.lightgroup
 l['as6_fill']=h;h['as6_source']=l;h['as6_helper']=True
 for d,expr in [(l.data,'p*(1-t)'),(h.data,'p*t')]:
  d.driver_remove('energy')
  drive(d,'energy',l,expr,{'p':'["as6_power"]','t':'["as6_t"]'})
 for i in range(3):drive(h.data,'color',l,'v',{'v':f'data.color[{i}]'},i)
 for prop in ('size','size_y','spread','diffuse_factor','specular_factor','transmission_factor','volume_factor','exposure','temperature'):
  if hasattr(l.data,prop):drive(h.data,prop,l,'v',{'v':'data.'+prop})
 return h
def members(s):
 return [l for l in s.objects if 'as6_t' in l and l.type=='LIGHT' and l.data.type=='AREA']
def group(l,vl,requested):
 name=requested[:48] or 'Area'
 i=1
 while vl.lightgroups.get(name):
  i+=1;name=requested[:46]+' '+str(i)
 l.lightgroup=vl.lightgroups.add(name=name).name
 l['as6_owned']=l.lightgroup
def pair(s,l,vl):
 if s.get('as7_layers'):raise ValueError('Pair before setup')
 if 'as6_t' in l or l.get('as6_helper'):raise ValueError('Already paired')
 if l.type!='LIGHT' or l.data.type!='AREA' or l.data.animation_data or not l.data.use_shadow:raise ValueError('Select an unanimated Area with Cast Shadow on')
 if l.data.users>1:l.data=l.data.copy()
 if not l.lightgroup:group(l,vl,l.name)
 elif not vl.lightgroups.get(l.lightgroup):vl.lightgroups.add(name=l.lightgroup)
 l['as6_power']=float(l.data.energy);l['as6_t']=0.
 l.id_properties_ui('as6_t').update(min=0.,max=1.,subtype='FACTOR')
 l.id_properties_ui('as6_power').update(min=0.,soft_max=5000.)
 h=make(l)
 for ray in channels.values():
  if '_as82_'+ray in l:blend_ray(l,ray,l['_as82_'+ray])
 return h
def sync(s,vl):
 main=members(s)
 for l in main:
  h=l.get('as6_fill')
  if not h or h.parent!=l or h.name not in s.objects:
   if h and h.parent!=l:
    l.data=l.data.copy()
    group(l,vl,l.lightgroup or l.name)
   h=make(l)
  if h.get('as6_helper') and h.location.z==0.:h.location.z=0.0001
  for obj,src,attrs in [(h,l,['lightgroup','hide_render','hide_viewport','visible_diffuse','visible_glossy','visible_transmission','visible_volume_scatter','visible_camera','visible_shadow']),(h.data,l.data,['shape','normalize','use_temperature']),(h.data.cycles,l.data.cycles,['use_multiple_importance_sampling'])]:
   for attr in attrs:
    if hasattr(src,attr) and getattr(obj,attr)!=getattr(src,attr):setattr(obj,attr,getattr(src,attr))
  if h.get('as6_owned')!=l.get('as6_owned',''):h['as6_owned']=l.get('as6_owned','')
 for p in list(s.objects):
  if not p.get('_as82_ray'):continue
  src=p.get('_as82_master')
  if src and src.name in s.objects:sync_part(p,src)
  elif not p.library and len(p.users_scene)==1:remove_part(p)
 for h in list(s.objects):
  if not h.get('as6_helper') or h.library:continue
  l=h.get('as6_source')
  if l and l in main and l.get('as6_fill')==h:continue
  name=h.get('as6_owned','')
  if len(h.users_scene)>1:continue
  bpy.data.objects.remove(h,do_unlink=True)
  if name and vl.lightgroups.get(name) and not any(o.lightgroup==name for o in s.objects) and not (s.world and s.world.lightgroup==name):
   prev=vl.active_lightgroup_index
   vl.active_lightgroup_index=vl.lightgroups.find(name)
   bpy.ops.scene.view_layer_remove_lightgroup()
   if len(vl.lightgroups):vl.active_lightgroup_index=min(prev,len(vl.lightgroups)-1)
busy=False
def tick():
 install_ui()
 try:
  if not busy and bpy.context.window and not bpy.app.is_job_running('RENDER') and bpy.context.scene:sync(bpy.context.scene,bpy.context.view_layer)
 except Exception:traceback.print_exc()
 return .35
def build(items,f,extract):
 def attr(k,t,b):return k+b'\0'+t+b'\0'+struct.pack('<I',len(b))+b

 H,_,w=next(iter(items.values())).shape
 ch={key+'.'+c:a[:,i,:] for key,a in items.items() for i,c in enumerate('BGR')}
 names=sorted(ch)
 box=struct.pack('<4i',0,0,w-1,H-1)
 head=struct.pack('<II',20000630,2)+attr(b'channels',b'chlist',b''.join(c.encode()+bytes([0])+struct.pack('<4i',2,0,1,1) for c in names)+b'\0')
 head+=attr(b'compression',b'compression',b'\0')+attr(b'dataWindow',b'box2i',box)+attr(b'displayWindow',b'box2i',box)+attr(b'lineOrder',b'lineOrder',b'\0')
 head+=attr(b'pixelAspectRatio',b'float',struct.pack('<f',1))+attr(b'screenWindowCenter',b'v2f',bytes(8))+attr(b'screenWindowWidth',b'float',struct.pack('<f',1))+b'\0'

 size=w*4*len(ch)
 with f.open('wb') as h:
  h.write(head)
  (np.arange(H,dtype='<u8')*(8+size)+len(head)+8*H).tofile(h)
  for y in range(H):
   h.write(struct.pack('<ii',y,size))
   for n in names:h.write(ch[n][y].tobytes())
 for k,a in items.items():assert np.array_equal(extract(f,k),a)

def exact(s,vl,r):
 global busy
 if s.get('as7_layers'):return mixed(s,vl,r,sys.modules.get('dome_live_local'))
 v=sys.modules.get('dome_live_local')
 if not v:raise ValueError('Enable Live Render Viewer')
 sync(s,vl);ls=members(s)
 if not ls:raise ValueError('No paired Area lights')
 for l in ls:
  if not vl.lightgroups.get(l.lightgroup) or any(o.lightgroup==l.lightgroup and o not in (l,l['as6_fill']) and o not in channel_parts(l) for o in s.objects) or (s.world and s.world.lightgroup==l.lightgroup):raise ValueError('Each pair needs a unique Light Group')
 r.mkdir(exist_ok=False,parents=True)
 ts=[l['as6_t'] for l in ls]
 prefix=vl.name+'.Combined'
 busy=True
 try:
  for l in ls:l['as6_fill'].hide_render=True;l['as6_t']=0.;l.update_tag()
  for x in [0,1]:
   for l in ls:l.data.use_shadow=not x
   for l in ls:
    for p in channel_parts(l):sync_part(p,p.parent)
   vl.update()
   if 'FINISHED' not in bpy.ops.render.render(scene=s.name):raise RuntimeError('Cancelled')
   v.snapshot(s,r/(str(x)+'.exr'))
 finally:
  for l,t in zip(ls,ts):
   l['as6_t']=t;l.data.use_shadow=True;l['as6_fill'].hide_render=l.hide_render;l.update_tag()
  busy=False;vl.update()
 def read(x,k):return v.extract(r/(str(x)+'.exr'),k)
 out={prefix:read(0,prefix).astype(np.float64)}
 for gr in vl.lightgroups:
  k=prefix+'_'+gr.name;a=read(0,k)
  t=next((t for l,t in zip(ls,ts) if l.lightgroup==gr.name),0.)
  out[k]=a*(1-t)+read(1,k)*t
  out[prefix]+=out[k].astype(np.float64)-a
 out[prefix]=out[prefix].astype('<f4')
 build(out,r/'Precise.exr',v.extract)
 for k,a in out.items():v.standalone(r/(bpy.path.clean_name(k)+'.exr'),a)
 a=out[prefix];hh,_,ww=a.shape
 im=bpy.data.images.new('Area Precise',ww,hh,float_buffer=True)
 try:
  p=np.ones((hh,ww,4),np.float32);p[:,:,:3]=a[::-1,::-1,:].transpose(0,2,1)
  im.pixels.foreach_set(p.ravel());im.update()
  if s.render.image_settings.file_format=='PNG':im.save_render(str(r/'Precise.png'),scene=s)
 finally:bpy.data.images.remove(im)
 return out

from bpy.app.handlers import persistent
def mode(s,full):
 if not s.get('as7_layers'):return
 for l in members(s):
  l['as7_full']=float(full);l.update_tag()
@persistent
def begin(s,*args):
 if not busy:
  for l in members(s):
   h=l.get('as6_fill')
   if h and h.parent==l:
    for k in channels.values():
     if getattr(h,k)!=getattr(l,k):setattr(h,k,getattr(l,k))
 if s.get('as7_layers'):
  mode(s,True)
@persistent
def end(s,*args):mode(s,False)
def setup(s,vl):
 if any(len(l.users_collection)!=1 or len(l.users_scene)!=1 for l in members(s)) or bpy.data.scenes.get(s.name)!=s:raise ValueError('Use local lights in one collection')
 if s.compositing_node_group or len(s.view_layers)!=1 or s.render.engine!='CYCLES':raise ValueError('Use a single Cycles layer with no compositor')
 sync(s,vl)
 lights=sorted(members(s),key=lambda l:l.lightgroup)
 if not lights:raise ValueError('No split lights')
 for l in lights:
  if not vl.lightgroups.get(l.lightgroup) or any(o.lightgroup==l.lightgroup and o not in (l,l['as6_fill']) and o not in channel_parts(l) for o in s.objects) or (s.world and s.world.lightgroup==l.lightgroup):raise ValueError('Use unique groups')
 layers=[];cols=[]
 for j,name in enumerate(['AS Blocked','AS Clear']):
  coll=bpy.data.collections.new(name)
  s.collection.children.link(coll);cols.append(coll)
  for l in lights:
   o=l if not j else l['as6_fill']
   prev=list(o.users_collection)
   coll.objects.link(o)
   for old in prev:old.objects.unlink(o)
  for l in lights:
   for p in channel_parts(l):sync_part(p,p.parent)
  layer=s.view_layers.new(name)
  layers.append(layer)
  for g in vl.lightgroups:
   if not layer.lightgroups.get(g.name):layer.lightgroups.add(name=g.name)
 for j,layer in enumerate(layers):
  layer.layer_collection.children[cols[1-j].name].exclude=True
  layer.update()
 vl.use=False
 s['as7_layers']=True
 for l in lights:
  l['as7_full']=0.
  for obj,expr in ((l,'p*(1-t)'),(l['as6_fill'],'p*t')):
   obj.data.driver_remove('energy')
   drive(obj.data,'energy',l,'p if full else '+expr,{'p':'["as6_power"]','t':'["as6_t"]','full':'["as7_full"]'})
 tr=bpy.data.node_groups.new('Area Final','CompositorNodeTree')
 s.compositing_node_group=tr
 tr.interface.new_socket(name='Image',in_out='OUTPUT',socket_type='NodeSocketColor')
 def node(t,x,y):
  n=tr.nodes.new(t);n.location=(x,y);return n
 link=tr.links.new
 refs=[]
 for j,layer in enumerate(layers):
  n=node('CompositorNodeRLayers',-650,500-950*j);n.scene=s;n.layer=layer.name
  refs.append(n)
 acc=refs[0].outputs['Image']
 for i,l in enumerate(lights):
  k='Combined_'+l.lightgroup
  d=node('ShaderNodeVectorMath',-250,250-i*230);d.operation='SUBTRACT'
  link(refs[1].outputs[k],d.inputs[0]);link(refs[0].outputs[k],d.inputs[1])
  n=node('ShaderNodeMix',i*240,500)
  n.data_type='RGBA';n.blend_type='ADD';n.clamp_result=False
  n.label=l.lightgroup
  link(acc,n.inputs[6]);link(d.outputs[0],n.inputs[7])
  drive(n.inputs[0],'default_value',l,'t',{'t':'["as6_t"]'})
  acc=n.outputs[2]
 link(acc,node('NodeGroupOutput',len(lights)*240,500).inputs[0])
 s.render.compositor_device='CPU'
 if hasattr(s.render,'use_compositing'):s.render.use_compositing=True
 vl.update()
class AS7_OT_setup(bpy.types.Operator):
 bl_idname='as7.setup'
 bl_label='Prepare two-layer F12 (test copy only)'
 bl_options={'UNDO','REGISTER'}
 def execute(self,c):
  try:setup(c.scene,c.view_layer)
  except Exception as e:self.report({'ERROR'},str(e));return {'CANCELLED'}
  return {'FINISHED'}

def mixed(s,vl,r,v):
 if not v:raise ValueError('Enable Live Render Viewer')
 if vl.name in {'AS Clear','AS Blocked'}:raise ValueError('Select original preview layer')
 if not s.compositing_node_group:raise ValueError('Missing compositor')
 ts={n.label:n.inputs[0].default_value for n in s.compositing_node_group.nodes if n.bl_idname=='ShaderNodeMix' and n.label}
 if set(ts)!={l.lightgroup for l in members(s)}:raise ValueError('Light layout changed. Rebuild from the pre-setup scene.')
 r.mkdir(exist_ok=False,parents=True)
 raw=r/'References.exr'
 v.snapshot(s,raw)
 def read(layer,k=''):return v.extract(raw,'AS '+layer+'.Combined'+k)
 key=vl.name+'.Combined'
 result={key:read('Blocked').astype('d')}
 for g in vl.lightgroups:
  suffix='_'+g.name
  base=read('Blocked',suffix)
  diff=(read('Clear',suffix)-base)*ts.get(g.name,0.)
  result[key+suffix]=base+diff
  result[key]+=diff
 result[key]=result[key].astype('<f4')
 image=v.extract(raw,'Composite.Combined')
 if not np.allclose(image,result[key],rtol=2e-5,atol=2e-5):raise ValueError('Result changed. Render again before export.')
 build(result,r/'Precise.exr',v.extract)
 for i,(k,x) in enumerate(result.items()):v.standalone(r/(str(i)+'_'+bpy.path.clean_name(k)+'.exr'),x)
 return result

class AS6_OT_export(bpy.types.Operator):
 bl_idname='as6.export'
 bl_label='Precise EXR (2 renders)'
 directory:bpy.props.StringProperty(subtype='DIR_PATH')
 def invoke(self,c,event):
  c.window_manager.fileselect_add(self);return {'RUNNING_MODAL'}
 def execute(self,c):
  try:
   r=Path(bpy.path.abspath(self.directory))/datetime.now().strftime('Area %Y%m%d-%H%M%S')
   exact(c.scene,c.view_layer,r)
   self.report({'INFO'},str(r/'Precise.exr')+('' if c.scene.get('as7_layers') else ' | Render Result is the unshadowed reference'))
  except Exception as e:self.report({'ERROR'},str(e));return {'CANCELLED'}
  return {'FINISHED'}
class AS6_OT_pair(bpy.types.Operator):
 bl_idname='as6.pair'
 bl_label='Split Area for Shadow Transparency'
 bl_options={'UNDO','REGISTER'}
 def execute(self,c):
  try:pair(c.scene,c.object,c.view_layer)
  except Exception as exc:self.report({'ERROR'},str(exc));return {'CANCELLED'}
  return {'FINISHED'}
class AS8_OT_group(bpy.types.Operator):
 bl_idname='as8.rename_group'
 bl_label='Light Group'
 bl_options={'UNDO','REGISTER'}
 name:bpy.props.StringProperty(name='Light Group',maxlen=49)
 def invoke(self,c,e):
  l=c.object.get('as6_source') or c.object
  self.name=l.lightgroup or l.name
  return c.window_manager.invoke_props_dialog(self)
 def execute(self,c):
  l=getattr(self,'target',None) or c.object.get('as6_source') or c.object
  s=c.scene;old=l.lightgroup;name=self.name.strip()
  h=l.get('as6_fill')
  if not name or len(name.encode())>48 or any(ch in name for ch in './\\'):
   self.report({'ERROR'},'Use 1-48 bytes without dots or slashes');return {'CANCELLED'}
  layers=list(s.view_layers) if s.get('as7_layers') else [c.view_layer]
  shared=lambda key:bool(key and ((s.world and s.world.lightgroup==key) or any(o not in (l,h) and o not in channel_parts(l) and o.lightgroup==key for o in s.objects)))
  if shared(name) or (old!=name and any(v.lightgroups.get(name) for v in layers)):
   self.report({'ERROR'},'Choose a new unique name');return {'CANCELLED'}
  rename=bool(old and not shared(old) and (s.get('as7_layers') or l.get('as6_owned')==old))
  tree=s.compositing_node_group if s.get('as7_layers') else None
  if tree and (not rename or any(not v.lightgroups.get(old) for v in layers)):
   self.report({'ERROR'},'Incomplete or shared group in fixed rig');return {'CANCELLED'}
  wires=[(x.from_node,x.to_socket) for x in tree.links if x.from_node.type=='R_LAYERS' and x.from_socket.name=='Combined_'+old] if tree else []
  if tree and len(wires)!=2:
   self.report({'ERROR'},'Cannot safely rename this compositor pass');return {'CANCELLED'}
  def assign(src,dst):
   for v in layers:
    g=v.lightgroups.get(src) if rename else None
    if g:g.name=dst
    elif not v.lightgroups.get(dst):v.lightgroups.add(name=dst)
    v.update_render_passes()
   l.lightgroup=dst
   if h:h.lightgroup=dst
   for p in channel_parts(l):p.lightgroup=dst
   if tree:
    for n in tree.nodes:
     if n.type=='R_LAYERS':n.layer=n.layer
     if n.type=='MIX' and n.label==src:n.label=dst
    for n,sock in wires:
     out=n.outputs['Combined_'+dst]
     if not any(x.from_socket==out for x in sock.links):tree.links.new(out,sock)
  try:assign(old,name)
  except Exception as exc:
   if rename:assign(name,old)
   self.report({'ERROR'},str(exc));return {'CANCELLED'}
  if old!=name:
   l['as6_owned']=name
   if h:h['as6_owned']=name
   if old and getattr(s,'dl_pass_name','')==old:s.dl_pass_name=name
  return {'FINISHED'}

def controls(col,ob):
 l=ob.get('as6_source') or ob
 box=col.column(align=True)
 if l.get('as6_fill'):
  row=box.row();row.enabled=l.data.use_shadow
  row.prop(l,'["as6_t"]',text='Shadow Transparency',slider=True)

 elif bpy.context.scene.get('as7_layers'):
  box.label(text='Fixed rig: pair before layer setup')
 else:
  box.operator('as6.pair',text='Enable Shadow Transparency',icon='LIGHT_AREA')



channels={'diffuse_factor':'visible_diffuse','specular_factor':'visible_glossy','transmission_factor':'visible_transmission','volume_factor':'visible_volume_scatter'}
def pieces(l):
 return [o for o in l.children if o.get('_as82_ray') and o.get('_as82_master')==l]
def channel_parts(l):
 return pieces(l)+(pieces(l['as6_fill']) if l.get('as6_fill') else [])
def sync_part(p,src):
 if p.data.cycles.use_multiple_importance_sampling!=src.data.cycles.use_multiple_importance_sampling:p.data.cycles.use_multiple_importance_sampling=src.data.cycles.use_multiple_importance_sampling
 for attr in ('lightgroup','hide_viewport','hide_render','visible_shadow'):
  if getattr(p,attr)!=getattr(src,attr):setattr(p,attr,getattr(src,attr))
 for attr in ('shape','normalize','use_temperature','use_shadow','use_shadow_jitter'):
  if hasattr(src.data,attr) and getattr(p.data,attr)!=getattr(src.data,attr):setattr(p.data,attr,getattr(src.data,attr))
 for k in ('receiver_collection','blocker_collection'):
  if getattr(p.light_linking,k)!=getattr(src.light_linking,k):setattr(p.light_linking,k,getattr(src.light_linking,k))
 if set(p.users_collection)!=set(src.users_collection):
  for coll in set(src.users_collection)-set(p.users_collection):coll.objects.link(p)
  for coll in set(p.users_collection)-set(src.users_collection):coll.objects.unlink(p)
def remove_part(p):
 d=p.data
 bpy.data.objects.remove(p,do_unlink=True)
 if d.users==0:bpy.data.lights.remove(d)
def blend_ray(l,ray,t):
 for src in (l,l.get('as6_fill')):
  if not src:continue
  if src.data.users>1:src.data=src.data.copy()
  p=next((o for o in pieces(src) if o['_as82_ray']==ray),None)
  if '_as82_mis' not in src:src['_as82_mis']=bool(src.data.cycles.use_multiple_importance_sampling)
  # Preserve the original Cycles sampling mode.
  if 0<t<1:
   if not p:
    d=src.data.copy();d.animation_data_clear()
    p=bpy.data.objects.new('AS | '+src.name+' | '+ray[8:],d)
    p['_as82_master']=src;p['_as82_ray']=ray
    p.parent=src;p.location.z=-0.0002*(1+list(channels.values()).index(ray));p.hide_select=True;p.visible_camera=False
    for k in channels.values():setattr(p,k,k==ray)
    sync_part(p,src)
    viewer=sys.modules.get('dome_live_local')
    if getattr(viewer,'solo',{}):
     for w in bpy.context.window_manager.windows:
      if w.as_pointer()!=viewer.floating:continue
      sp=w.screen.areas[0].spaces.active
      if sp.type=='VIEW_3D' and sp.local_view:p.local_view_set(sp,src.lightgroup==viewer.solo.get('name'))
    for i in range(3):drive(d,'color',src,'v',{'v':f'data.color[{i}]'},i)
    for k in ('size','size_y','spread','temperature','exposure'):
     if hasattr(d,k):drive(d,k,src,'v',{'v':'data.'+k})
    drive(d,'energy',src,'p*t',{'p':'data.energy','t':'["_as82_'+ray+'"]'})
   src['_as82_'+ray]=float(t)
  else:
   if p:remove_part(p)
   if '_as82_'+ray in src:del src['_as82_'+ray]
  setattr(src,ray,t>=1)
  src.update_tag()
def ray_prop(ray):
 def get(o):return float(o.get('_as82_'+ray,getattr(o,ray)))
 def setval(o,t):o['_as82_pending_'+ray]=float(t)
 def update(o,c):
  t=o.get('_as82_pending_'+ray)
  if t is not None:
   del o['_as82_pending_'+ray]
   blend_ray(o,ray,t)
 return bpy.props.FloatProperty(min=0,max=1,precision=2,default=1.0,get=get,set=setval,update=update,options=set())
def rename_update(o,c):
 name=o.get('_as82_text','')
 if '_as82_text' in o:del o['_as82_text']
 if name==o.lightgroup:return
 class Request:
  def report(self,level,msg):
   def draw(self,ctx):self.layout.label(text=msg)
   if not bpy.app.background:c.window_manager.popup_menu(draw,title='Light Group',icon='ERROR')
   print('Area group:',msg)
 req=Request();req.name=name;req.target=o
 AS8_OT_group.execute(req,c)
def register_fields():
 bpy.types.Object.as82_group=bpy.props.StringProperty(name='Light Group',get=lambda o:o.lightgroup,set=lambda o,t:o.__setitem__('_as82_text',t),update=rename_update,options=set())
 for ray in channels.values():setattr(bpy.types.Object,'as82_'+ray,ray_prop(ray))
def unregister_fields():
 del bpy.types.Object.as82_group
 for ray in channels.values():delattr(bpy.types.Object,'as82_'+ray)


def mapped_rows(rows,ob):
 return [('prop',ob,'as82_'+channels[r[2]],r[3],r[4]) if r[0]=='prop' and r[2] in channels else r for r in rows]
hooks=[]
def install_ui():
 mod=next((m for k,m in tuple(sys.modules.items()) if k.endswith('.blenda4d.lights') and hasattr(m,'kinds')),None)
 if not mod:return
 spec=mod.kinds.KINDS.get('area_light')
 if not spec:return
 pages=spec['pages'];orig=pages.get('SHADOW')
 if not orig or any(orig is f for p,key,o,f in hooks):return
 original_general=pages.get('OBJECT')
 def general(col,ob):
  l=ob.get('as6_source') or ob
  if not l.get('as6_fill') or bpy.context.scene.render.engine!='CYCLES':return original_general(col,ob)
  for r in mod.rows_general(l):
   if r[0]=='prop' and r[2]=='energy':col.prop(l,'["as6_power"]',text='Intensity (W)')
   else:mod.draw_rows(col,[r])
 if original_general:
  hooks.append((pages,'OBJECT',original_general,general));pages['OBJECT']=general
 original_details=pages.get('DETAILS')
 def details(col,ob):
  if ob.type!='LIGHT' or ob.data.type!='AREA' or bpy.context.scene.render.engine!='CYCLES':
   return original_details(col,ob)
  l=ob.get('as6_source') or ob
  for r in mapped_rows(mod.rows_details(l),l):
   if r[0]=='prop' and r[2].startswith('as82_'):col.prop(l,r[2],text=r[3],slider=True)
   else:mod.draw_rows(col,[r])
  col.prop(l,'as82_group',text='Light Group')
 def shadow(col,ob):
  if ob.type=='LIGHT' and ob.data.type=='AREA':controls(col,ob)
  orig(col,ob)
 hooks.append((pages,'SHADOW',orig,shadow));pages['SHADOW']=shadow
 if original_details:
  hooks.append((pages,'DETAILS',original_details,details));pages['DETAILS']=details

class AS6_PT_panel(bpy.types.Panel):
 bl_label='Area Light Update'
 bl_space_type='PROPERTIES'
 bl_region_type='WINDOW'
 bl_context='data'
 @classmethod
 def poll(cls,c):return c.object and c.object.type=='LIGHT' and c.object.data.type=='AREA'
 def draw(self,c):
  l=c.object.get('as6_source') or c.object
  col=self.layout
  controls(col,l)
  col.prop(l,'as82_group',text='Light Group')
  if c.scene.get('as7_layers') and l.get('as6_fill'):col.operator('as6.export',text='Export F12 groups (EXR)');return
  if not l.get('as6_fill'):return
  col.operator('as7.setup')
  col.operator('as6.export')
  col.label(text='Render Result = last reference only')
handlers=[(bpy.app.handlers.render_init,begin),(bpy.app.handlers.render_complete,end),(bpy.app.handlers.render_cancel,end)]
def register():
 register_fields()
 bpy.utils.register_class(AS8_OT_group)
 for seq,fn in handlers:seq.append(fn)
 bpy.utils.register_class(AS7_OT_setup)
 bpy.app.timers.register(tick,persistent=True)
 for x in (AS6_OT_export,AS6_OT_pair,AS6_PT_panel):bpy.utils.register_class(x)
def unregister():
 unregister_fields()
 for p,key,o,f in reversed(hooks):
  if p.get(key) is f:p[key]=o
 hooks.clear()
 bpy.utils.unregister_class(AS8_OT_group)
 for seq,fn in handlers:
  if fn in seq:seq.remove(fn)
 bpy.utils.unregister_class(AS7_OT_setup)
 if bpy.app.timers.is_registered(tick):bpy.app.timers.unregister(tick)
 for x in (AS6_PT_panel,AS6_OT_pair,AS6_OT_export):bpy.utils.unregister_class(x)






