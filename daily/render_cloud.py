import bpy, sys, os, math, json, random
from mathutils import Vector

argv = sys.argv
args = argv[argv.index("--")+1:] if "--" in argv else []
def arg(name, default=None):
    if name in args:
        i = args.index(name)
        return args[i+1] if i+1 < len(args) and not args[i+1].startswith("--") else True
    return default

TEMPLATE = str(arg("--template", "generic-3d"))
SPEC_PATH = str(arg("--spec", "/kaggle/input/autotube-job/job_spec.json"))
W = int(arg("--w", 720))
H = int(arg("--h", 1280))
TOTAL = int(arg("--total", 900))
FRAMES = int(arg("--frames", 900))
SAMPLES = int(arg("--samples", 16))
OUT = str(arg("--out", "/kaggle/working/frames"))
START = int(arg("--start", 0))

spec = {}
try:
    if os.path.exists(SPEC_PATH):
        spec = json.load(open(SPEC_PATH, encoding="utf-8-sig"))
except Exception:
    pass

scene = bpy.context.scene

# Cycles GPU single T4
prefs = bpy.context.preferences.addons['cycles'].preferences
try:
    prefs.compute_device_type = 'CUDA'
    prefs.refresh_devices()
    cuda = [d for d in prefs.devices if d.type == 'CUDA']
    for d in prefs.devices:
        d.use = False
    if cuda:
        cuda[0].use = True
        print("CUDA_GPU:", cuda[0].name, flush=True)
        scene.render.engine = 'CYCLES'
        scene.cycles.device = 'GPU'
    else:
        scene.render.engine = 'CYCLES'
        scene.cycles.device = 'CPU'
except Exception as e:
    print("GPU_SETUP_WARN:", e, flush=True)
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'

scene.cycles.samples = SAMPLES
scene.cycles.use_denoising = True
try:
    scene.cycles.denoiser = 'OPENIMAGEDENOISE'
    scene.cycles.denoising_use_gpu = False
except Exception:
    pass

try:
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
except Exception:
    pass
scene.view_settings.exposure = -0.45

world = scene.world or bpy.data.worlds.new("World")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes.get("Background")
if bg:
    bg.inputs[0].default_value = (0.005, 0.009, 0.018, 1.0)
    bg.inputs[1].default_value = 1.0
scene.render.film_transparent = False

def add_area(name, loc, energy, size, color, look_at=(0,0,13.5)):
    data = bpy.data.lights.new(name, 'AREA')
    data.energy = energy; data.size = size; data.color = color
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob); ob.location = loc
    direction = Vector(look_at) - ob.location
    ob.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()

def make_camera(lens=50):
    cam_data = bpy.data.cameras.new("Cam")
    cam = bpy.data.objects.new("Cam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam_data.lens = lens
    return cam

if TEMPLATE == "engine-four-stroke":
    # engine.blend already loaded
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

    add_area("Key",  (-30, -40, 35), 80000, 40, (1.0, 0.95, 0.85))
    add_area("Fill", ( 35, -30, 25), 35000, 50, (0.65, 0.8, 1.0))
    add_area("Rim",  (  0,  45, 30), 60000, 35, (0.4, 0.75, 1.0))
    cam = make_camera(50)

    actions = [a for a in bpy.data.actions if a.frame_range[1] > a.frame_range[0]]
    action_min = min(a.frame_range[0] for a in actions) if actions else 0
    action_max = max(a.frame_range[1] for a in actions) if actions else 480
    cycle_len = max(1.0, action_max - action_min)

    def update(i):
        u = max(0.0, min(1.0, i / max(1, TOTAL - 1)))
        phase = (i / max(1, TOTAL)) * cycle_len * 2.0
        f = action_min + (phase % cycle_len)
        scene.frame_set(int(f), subframe=f - int(f))
        az = math.radians(-24 + 48 * u)
        z = 20.0 + (15.0 - 20.0) * u
        r = 70.0 * (1.0 - 0.12 * u)
        center = Vector((0, 0, 13.5))
        cam.location = center + Vector((math.sin(az)*r, -math.cos(az)*r, z - center.z))
        look = center + Vector((0, 0, 2.0))
        cam.rotation_euler = (look - cam.location).to_track_quat('-Z', 'Y').to_euler()

else:
    # CLEAR_DEFAULT_GENERIC
    for _obj in list(bpy.data.objects):
        bpy.data.objects.remove(_obj, do_unlink=True)
    title = spec.get("title") or spec.get("topic") or "3D Explainer"
    seed_val = abs(hash(title)) % (2**31 - 1)
    rng = random.Random(seed_val)

    bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, -2.2))
    floor = bpy.context.object
    fmat = bpy.data.materials.new("Floor")
    fmat.use_nodes = True
    bsdf = fmat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.015, 0.02, 0.03, 1)
        bsdf.inputs["Roughness"].default_value = 0.25
        bsdf.inputs["Metallic"].default_value = 0.6
    floor.data.materials.append(fmat)

    def emit_mat(name, color, strength=4.0):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs[0].default_value = (*color, 1)
        em.inputs[1].default_value = strength
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(em.outputs[0], out.inputs[0])
        return m

    def metal_mat(name, color, rough=0.22, metal=0.9):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        b = m.node_tree.nodes.get("Principled BSDF")
        b.inputs["Base Color"].default_value = (*color, 1)
        b.inputs["Roughness"].default_value = rough
        b.inputs["Metallic"].default_value = metal
        return m

    c1 = rng.choice([(0.15, 0.55, 1.0), (0.85, 0.25, 0.6), (0.1, 0.85, 0.75), (1.0, 0.55, 0.1)])
    m_core = emit_mat("Core", c1, 7.0)
    m_metal = metal_mat("Metal", (0.65, 0.72, 0.8), 0.18, 0.95)
    m_dark = metal_mat("Dark", (0.06, 0.08, 0.12), 0.3, 0.85)

    hero = bpy.data.objects.new("HeroRoot", None)
    scene.collection.objects.link(hero)

    choice = seed_val % 3
    if choice == 0:
        bpy.ops.mesh.primitive_torus_knot_add(major_radius=1.3, minor_radius=0.38, major_segments=160, minor_segments=32, location=(0,0,0))
        ob = bpy.context.object; ob.data.materials.append(m_metal); ob.parent = hero
    elif choice == 1:
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1.5, location=(0,0,0))
        ob = bpy.context.object; ob.data.materials.append(m_metal); ob.parent = hero
        for k in range(4):
            bpy.ops.mesh.primitive_torus_add(major_radius=2.2 + k*0.25, minor_radius=0.025, major_segments=96, minor_segments=12, location=(0,0,0))
            ring = bpy.context.object
            ring.rotation_euler = (rng.uniform(0,3.14), rng.uniform(0,3.14), rng.uniform(0,3.14))
            ring.data.materials.append(m_core if k % 2 == 0 else m_metal)
            ring.parent = hero
    else:
        for k in range(5):
            bpy.ops.mesh.primitive_uv_sphere_add(radius=0.22, location=(math.cos(k*1.256)*1.4, math.sin(k*1.256)*1.4, (k-2)*0.35))
            sp = bpy.context.object
            sp.data.materials.append(m_core if k % 2 == 0 else m_metal)
            sp.parent = hero
        bpy.ops.mesh.primitive_cylinder_add(radius=0.12, depth=4.0, location=(0,0,0))
        bar = bpy.context.object; bar.data.materials.append(m_dark); bar.parent = hero

    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.55, location=(0,0,0))
    core = bpy.context.object; core.data.materials.append(m_core)

    particles = []
    for k in range(36):
        ang = rng.uniform(0, 6.283); rad = rng.uniform(2.4, 4.6); z = rng.uniform(-1.2, 2.4)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=rng.uniform(0.035, 0.08), location=(math.cos(ang)*rad, math.sin(ang)*rad, z))
        p = bpy.context.object
        p.data.materials.append(m_core if k % 3 == 0 else m_dark)
        particles.append((p, ang, rad, z, rng.uniform(0.3, 1.1)))

    add_area("Key",  (-6, -8, 7), 900, 6, (1.0, 0.95, 0.9), look_at=(0,0,0.5))
    add_area("Fill", ( 7, -5, 4), 450, 7, (0.5, 0.7, 1.0), look_at=(0,0,0.5))
    add_area("Rim",  ( 0,  8, 5), 700, 5, (*c1,), look_at=(0,0,0.5))
    pl = bpy.data.lights.new("CoreLight", 'POINT'); pl.energy = 140; pl.color = c1
    plo = bpy.data.objects.new("CoreLight", pl); scene.collection.objects.link(plo); plo.location = (0, 0, 0.2)

    cam = make_camera(42)

    def update(i):
        u = i / max(1, TOTAL - 1)
        hero.rotation_euler = (0.35 * math.sin(u * math.pi * 2), 0.7 * u * math.pi * 2, 0.25 * math.cos(u * math.pi * 4))
        core.scale = (1.0 + 0.18 * math.sin(u * math.pi * 12),) * 3
        for p, ang, rad, z, spd in particles:
            a = ang + u * math.pi * 2 * spd
            p.location = (math.cos(a) * rad, math.sin(a) * rad, z + 0.35 * math.sin(u * math.pi * 4 * spd + ang))
        pl.energy = 120 + 60 * (0.5 + 0.5 * math.sin(u * math.pi * 10))
        az = math.radians(-35 + 70 * u); rad_cam = 9.5 - 2.2 * u; z_cam = 2.8 + 1.2 * math.sin(u * math.pi)
        cam.location = Vector((math.sin(az) * rad_cam, -math.cos(az) * rad_cam, z_cam))
        look = Vector((0, 0, 0.35))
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
    update(i)
    scene.render.filepath = p
    bpy.ops.render.render(write_still=True)
    if i % 10 == 0 or i == START:
        print(f"CLOUD_SAVED {i}", flush=True)
print("CLOUD_DONE", flush=True)
