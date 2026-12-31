import bpy, sys, os, math
from mathutils import Vector

argv = sys.argv
args = argv[argv.index("--")+1:] if "--" in argv else []
def arg(name, default=None):
    if name in args:
        i = args.index(name)
        return args[i+1] if i+1 < len(args) and not args[i+1].startswith("--") else True
    return default

START = int(arg("--start", 0))
FRAMES = int(arg("--frames", 900))
W = int(arg("--w", 720))
H = int(arg("--h", 1280))
OUT = str(arg("--out", r"C:\Users\Vansh\AutoTube\daily\frames_engine"))
TOTAL = int(arg("--total", 900))
CYCLES = float(arg("--cycles", 2.0))

scene = bpy.context.scene
avail = [i.identifier for i in bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items]
for eng in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
    if eng in avail:
        scene.render.engine = eng
        break
else:
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 8
    scene.cycles.device = 'CPU'

if hasattr(scene, "eevee"):
    for a, v in (("taa_render_samples", 8), ("use_gtao", True), ("use_shadows", True)):
        if hasattr(scene.eevee, a):
            try: setattr(scene.eevee, a, v)
            except Exception: pass
    for a in ("use_raytracing", "use_ssr", "use_ssr_refraction"):
        if hasattr(scene.eevee, a):
            try: setattr(scene.eevee, a, False)
            except Exception: pass

try:
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
except Exception:
    pass
scene.view_settings.exposure = -0.5

world = scene.world or bpy.data.worlds.new("World")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes.get("Background")
if bg:
    bg.inputs[0].default_value = (0.005, 0.009, 0.018, 1.0)
    bg.inputs[1].default_value = 1.0
scene.render.film_transparent = False

bpy.ops.mesh.primitive_plane_add(size=500, location=(0, 0, -11.5))
floor = bpy.context.object
mat = bpy.data.materials.new("FloorMat")
mat.use_nodes = True
bsdf = mat.node_tree.nodes.get("Principled BSDF")
if bsdf:
    bsdf.inputs["Base Color"].default_value = (0.02, 0.025, 0.035, 1)
    bsdf.inputs["Roughness"].default_value = 0.35
    bsdf.inputs["Metallic"].default_value = 0.2
floor.data.materials.append(mat)

def add_area(name, loc, energy, size, color):
    data = bpy.data.lights.new(name, 'AREA')
    data.energy = energy
    data.size = size
    data.color = color
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.location = loc
    direction = Vector((0, 0, 13.5)) - ob.location
    ob.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()

add_area("Key",  (-30, -40, 35), 80000, 40, (1.0, 0.95, 0.85))
add_area("Fill", ( 35, -30, 25), 35000, 50, (0.65, 0.8, 1.0))
add_area("Rim",  (  0,  45, 30), 60000, 35, (0.4, 0.75, 1.0))

cam_data = bpy.data.cameras.new("Cam")
cam = bpy.data.objects.new("Cam", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
cam_data.lens = 50

actions = [a for a in bpy.data.actions if a.frame_range[1] > a.frame_range[0]]
action_min = min(a.frame_range[0] for a in actions) if actions else 0
action_max = max(a.frame_range[1] for a in actions) if actions else 480
cycle_len = max(1.0, action_max - action_min)

def update_cam(i):
    u = max(0.0, min(1.0, i / (TOTAL - 1)))
    az = math.radians(-24 + 48 * u)
    z = 20.0 + (15.0 - 20.0) * u
    r = 70.0 * (1.0 - 0.12 * u)
    center = Vector((0, 0, 13.5))
    cam.location = center + Vector((math.sin(az)*r, -math.cos(az)*r, z - center.z))
    look = center + Vector((0, 0, 2.0))
    cam.rotation_euler = (look - cam.location).to_track_quat('-Z', 'Y').to_euler()

scene.render.resolution_x = W
scene.render.resolution_y = H
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGB'
os.makedirs(OUT, exist_ok=True)

for i in range(START, START + FRAMES):
    p = os.path.join(OUT, f"f_{i:04d}.png")
    if os.path.exists(p):
        continue
    phase = (i / max(1, TOTAL)) * cycle_len * CYCLES
    f = action_min + (phase % cycle_len)
    scene.frame_set(int(f), subframe=f - int(f))
    update_cam(i)
    scene.render.filepath = p
    bpy.ops.render.render(write_still=True)
    if i % 10 == 0 or i == START:
        print(f"LOCAL_SAVED {i}", flush=True)
print("LOCAL_DONE", flush=True)
