"""
blender_scene.py  -  FIXED Blender script (the LLM never writes this).
Usage: blender -b --python blender_scene.py -- scene.json out_dir
It builds one scene from JSON, animates the camera, and renders PNG frames.
"""
import bpy, sys, json, math, os

argv = sys.argv[sys.argv.index("--") + 1:]
cfg = json.load(open(argv[0], encoding="utf-8"))
out_dir = argv[1]

FPS = int(cfg.get("fps", 24))
FRAMES = max(24, int(round(cfg["duration"] * FPS)))
RES_X, RES_Y = cfg.get("res", [1080, 1920])
SAMPLES = int(cfg.get("samples", 32))

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


# ---------------------------------------------------------------- helpers
def hex_to_lin(h, default=(0.8, 0.8, 0.8)):
    try:
        h = h.lstrip("#")
        r, g, b = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        return tuple(c ** 2.2 for c in (r, g, b))
    except Exception:
        return default


def set_input(node, name, value):
    try:
        node.inputs[name].default_value = value
    except Exception:
        pass


def make_mat(color_hex, rough=0.3, emit=0.0):
    m = bpy.data.materials.new("mat")
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    r, g, bl = hex_to_lin(color_hex)
    set_input(b, "Base Color", (r, g, bl, 1))
    set_input(b, "Roughness", rough)
    set_input(b, "Coat Weight", 0.4)          # glossy plastic look
    set_input(b, "Specular IOR Level", 0.6)
    if emit > 0:
        set_input(b, "Emission Color", (r, g, bl, 1))
        set_input(b, "Emission Strength", emit)
    return m


def smooth(obj):
    try:
        for p in obj.data.polygons:
            p.use_smooth = True
    except Exception:
        pass


def add_part(kind, loc, scale, rot_deg, mat, parent):
    rot = [math.radians(a) for a in rot_deg]
    if kind == "sphere":
        bpy.ops.mesh.primitive_uv_sphere_add(radius=1, location=loc, rotation=rot, segments=48, ring_count=24)
    elif kind == "cube":
        bpy.ops.mesh.primitive_cube_add(size=2, location=loc, rotation=rot)
    elif kind == "cylinder":
        bpy.ops.mesh.primitive_cylinder_add(radius=1, depth=2, location=loc, rotation=rot, vertices=48)
    elif kind == "cone":
        bpy.ops.mesh.primitive_cone_add(radius1=1, depth=2, location=loc, rotation=rot, vertices=48)
    elif kind == "torus":
        bpy.ops.mesh.primitive_torus_add(location=loc, rotation=rot, major_radius=1, minor_radius=0.35)
    else:
        bpy.ops.mesh.primitive_uv_sphere_add(radius=1, location=loc, rotation=rot)
    o = bpy.context.object
    o.scale = scale
    o.data.materials.append(mat)
    smooth(o)
    o.parent = parent
    return o


def build_object(spec):
    pos = spec.get("pos", [0, 0, 1])
    scl = spec.get("scale", [1, 1, 1])
    if isinstance(scl, (int, float)):
        scl = [scl, scl, scl]
    rot = spec.get("rot", [0, 0, 0])
    color = spec.get("color", "#ffffff")
    kind = spec.get("type", "sphere")
    mat = make_mat(color, rough=spec.get("rough", 0.3), emit=spec.get("glow", 0.0))

    root = bpy.data.objects.new("root", None)
    scene.collection.objects.link(root)
    root.location = pos
    root.rotation_euler = [math.radians(a) for a in rot]

    if kind == "heart":
        s = scl[0]
        add_part("sphere", (-0.5 * s, 0, 0.35 * s), (0.62 * s,) * 3, (0, 0, 0), mat, root)
        add_part("sphere", (0.5 * s, 0, 0.35 * s), (0.62 * s,) * 3, (0, 0, 0), mat, root)
        add_part("cone", (0, 0, -0.35 * s), (0.98 * s, 0.62 * s, 0.75 * s), (180, 0, 0), mat, root)
    elif kind == "tentacle":
        base_r, length = scl[0], scl[2]
        n = 14
        for i in range(n):
            t = i / (n - 1)
            x = t * length
            z = math.sin(t * 5.0) * 0.25 * length * 0.3 - t * 0.15 * length
            y = math.sin(t * 3.0 + 1.0) * 0.2 * length * 0.3
            r = base_r * (1 - 0.85 * t) + 0.02
            add_part("sphere", (x, y, z), (r, r, r), (0, 0, 0), mat, root)
    else:
        add_part(kind, (0, 0, 0), scl, (0, 0, 0), mat, root)

    # ---- animation (keyframes only, no fcurve access)
    anim = spec.get("anim", "none")
    if anim == "spin":
        step = 10
        for f in range(1, FRAMES + step, step):
            f = min(f, FRAMES)
            root.rotation_euler[2] = math.radians(rot[2] + 360 * (f - 1) / FRAMES)
            root.keyframe_insert("rotation_euler", frame=f)
    elif anim == "pulse":
        base = list(root.scale)
        beat = 20
        for f in range(1, FRAMES + beat, beat):
            for k, factor in ((0, 1.0), (6, 1.22), (12, 1.0)):
                ff = min(f + k, FRAMES)
                root.scale = [b * factor for b in base]
                root.keyframe_insert("scale", frame=ff)
    elif anim == "float":
        z0 = pos[2]
        for f in range(1, FRAMES + 24, 24):
            for k, dz in ((0, 0), (12, 0.35)):
                ff = min(f + k, FRAMES)
                root.location = (pos[0], pos[1], z0 + dz)
                root.keyframe_insert("location", frame=ff)
    return root


# ---------------------------------------------------------------- world / bg
bg_hex = cfg.get("bg", "#0b1d3a")
bg = hex_to_lin(bg_hex)
world = bpy.data.worlds.new("World")
scene.world = world
try:
    world.use_nodes = True
except Exception:
    pass
try:
    wb = world.node_tree.nodes["Background"]
    wb.inputs[0].default_value = (bg[0], bg[1], bg[2], 1)
    wb.inputs[1].default_value = 1.0
except Exception:
    pass

# floor
bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 0, 0))
floor = bpy.context.object
floor.data.materials.append(make_mat(bg_hex, rough=0.55))

# ---------------------------------------------------------------- objects
for spec in cfg.get("objects", [])[:16]:
    try:
        build_object(spec)
    except Exception as e:
        print("object failed:", spec, e)

# ---------------------------------------------------------------- lights
def add_area(name, loc, energy, size, color=(1, 1, 1)):
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy = energy
    ld.size = size
    ld.color = color
    lo = bpy.data.objects.new(name, ld)
    scene.collection.objects.link(lo)
    lo.location = loc
    c = lo.constraints.new("TRACK_TO")
    c.target = target
    c.track_axis = "TRACK_NEGATIVE_Z"
    c.up_axis = "UP_Y"

target = bpy.data.objects.new("target", None)
scene.collection.objects.link(target)
target.location = (0, 0, 1.2)

add_area("key", (5, -6, 7), 1800, 5)
add_area("fill", (-6, -4, 3), 700, 6, (0.85, 0.9, 1.0))
add_area("rim", (0, 7, 5), 1200, 4, (1.0, 0.9, 0.8))

# ---------------------------------------------------------------- camera
rig = bpy.data.objects.new("rig", None)
scene.collection.objects.link(rig)
cam_data = bpy.data.cameras.new("cam")
cam_data.lens = 40
cam = bpy.data.objects.new("cam", cam_data)
scene.collection.objects.link(cam)
cam.parent = rig
scene.camera = cam
tc = cam.constraints.new("TRACK_TO")
tc.target = target
tc.track_axis = "TRACK_NEGATIVE_Z"
tc.up_axis = "UP_Y"

motion = cfg.get("motion", "orbit")
d_far, d_near, height = 13.0, 8.0, 3.0

def cam_at(dist, frame):
    cam.location = (0, -dist, height)
    cam.keyframe_insert("location", frame=frame)

def rig_at(angle, frame):
    rig.rotation_euler = (0, 0, math.radians(angle))
    rig.keyframe_insert("rotation_euler", frame=frame)

if motion == "zoom_in":
    cam_at(d_far, 1); cam_at(d_near, FRAMES); rig_at(0, 1); rig_at(10, FRAMES)
elif motion == "zoom_out":
    cam_at(d_near, 1); cam_at(d_far, FRAMES); rig_at(10, 1); rig_at(0, FRAMES)
elif motion == "pan_up":
    cam_at(11, 1); cam_at(11, FRAMES)
    target.location = (0, 0, 0.5); target.keyframe_insert("location", frame=1)
    target.location = (0, 0, 2.5); target.keyframe_insert("location", frame=FRAMES)
else:  # orbit
    cam_at(11, 1); cam_at(10, FRAMES); rig_at(-30, 1); rig_at(40, FRAMES)

# ---------------------------------------------------------------- render
scene.frame_start = 1
scene.frame_end = FRAMES
scene.render.fps = FPS
scene.render.resolution_x = RES_X
scene.render.resolution_y = RES_Y
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.film_transparent = False
scene.render.filepath = os.path.join(out_dir, "f_")

for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try:
        scene.render.engine = eng
        break
    except TypeError:
        continue
try:
    scene.eevee.taa_render_samples = SAMPLES
except Exception:
    pass

bpy.ops.render.render(animation=True)
print("RENDER_DONE", FRAMES)
