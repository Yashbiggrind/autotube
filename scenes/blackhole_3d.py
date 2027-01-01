import bpy, math, random, sys, os, argparse
from mathutils import Vector

argv = sys.argv
args = argv[argv.index("--")+1:] if "--" in argv else []
p = argparse.ArgumentParser()
p.add_argument("--start", type=int, default=1)
p.add_argument("--end", type=int, default=900)
p.add_argument("--out", type=str, default="frames")
p.add_argument("--samples", type=int, default=16)
p.add_argument("--w", type=int, default=1080)
p.add_argument("--h", type=int, default=1920)
a = p.parse_args(args)

ROOT = os.path.abspath(".")
ASSETS = os.path.join(ROOT, "assets")

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = a.samples
scene.cycles.use_denoising = True
try:
    scene.cycles.denoiser = 'OPENIMAGEDENOISE'
    scene.cycles.denoising_use_gpu = False
except Exception:
    pass
try:
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.05
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.cycles.transmission_bounces = 4
    scene.cycles.transparent_max_bounces = 8
    scene.cycles.volume_bounces = 0
except Exception:
    pass
scene.render.resolution_x = a.w
scene.render.resolution_y = a.h
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGB'
scene.render.film_transparent = False
scene.render.fps = 30
scene.frame_start = 1
scene.frame_end = 900
try:
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.35
except Exception:
    pass
try:
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
except Exception:
    pass
scene.view_settings.exposure = 0.15
OUT = os.path.abspath(a.out)
os.makedirs(OUT, exist_ok=True)

def set_new_interp(interp):
    try:
        bpy.context.preferences.edit.keyframe_new_interpolation_type = interp
    except Exception:
        pass

def set_in(node, names, value):
    for n in names:
        if n in node.inputs:
            try:
                node.inputs[n].default_value = value
                return True
            except Exception:
                pass
    return False

def mat_principled(name, base=(0.8,0.8,0.8,1), metallic=0.0, roughness=0.5,
                   emission=None, emission_strength=0.0, transmission=0.0, ior=1.45, bump=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs[0], out.inputs[0])
    set_in(bsdf, ["Base Color"], base)
    set_in(bsdf, ["Metallic"], metallic)
    set_in(bsdf, ["Roughness"], roughness)
    if transmission:
        set_in(bsdf, ["Transmission Weight", "Transmission"], transmission)
        set_in(bsdf, ["IOR"], ior)
    if emission:
        set_in(bsdf, ["Emission Color", "Emission"], (emission[0], emission[1], emission[2], 1))
        set_in(bsdf, ["Emission Strength"], emission_strength)
    if bump > 0:
        tex = nt.nodes.new("ShaderNodeTexNoise")
        tex.inputs["Scale"].default_value = 35.0
        tex.inputs["Detail"].default_value = 6.0
        bmp = nt.nodes.new("ShaderNodeBump")
        bmp.inputs["Strength"].default_value = bump
        nt.links.new(tex.outputs["Fac"], bmp.inputs["Height"])
        nt.links.new(bmp.outputs[0], bsdf.inputs["Normal"])
    return m

def mat_emission(name, color=(1,0.5,0.1), strength=10.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs[0].default_value = (color[0], color[1], color[2], 1)
    em.inputs[1].default_value = strength
    nt.links.new(em.outputs[0], out.inputs[0])
    return m

def mat_glass(name):
    return mat_principled(name, base=(0.75,0.85,1.0,1), metallic=0.0, roughness=0.04, transmission=1.0, ior=1.45)

def mat_rim(name, color=(0.55,0.8,1.0), strength=35.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.5
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = 'EASE'
    e0 = ramp.color_ramp.elements[0]; e0.position = 0.0; e0.color = (0,0,0,1)
    e1 = ramp.color_ramp.elements[1]; e1.position = 1.0; e1.color = (1,1,1,1)
    mid = ramp.color_ramp.elements.new(0.82); mid.color = (0,0,0,1)
    top = ramp.color_ramp.elements.new(0.96); top.color = (1,1,1,1)
    trans = nt.nodes.new("ShaderNodeBsdfTransparent")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs[0].default_value = (color[0], color[1], color[2], 1)
    em.inputs[1].default_value = strength
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lw.outputs["Facing"], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], mix.inputs[0])
    nt.links.new(trans.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs[0])
    return m

def add_sphere(name, loc, radius, mat, parent=None, segments=32, rings=16):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=radius, segments=segments, ring_count=rings, location=loc)
    o = bpy.context.object; o.name = name
    if mat: o.data.materials.append(mat)
    if parent: o.parent = parent
    return o

def add_cube(name, loc, scale, mat, parent=None, bevel=0.02):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object; o.name = name; o.scale = scale
    try:
        bpy.context.view_layer.objects.active = o
        o.select_set(True)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        o.select_set(False)
    except Exception:
        pass
    if bevel:
        try:
            mod = o.modifiers.new("Bevel", 'BEVEL'); mod.width = bevel; mod.segments = 2
        except Exception:
            pass
    if mat: o.data.materials.append(mat)
    if parent: o.parent = parent
    return o

def add_cyl(name, loc, radius, depth, rot, mat, parent=None, vertices=16):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=depth, location=loc, rotation=rot)
    o = bpy.context.object; o.name = name
    if mat: o.data.materials.append(mat)
    if parent: o.parent = parent
    return o

def add_torus(name, loc, major, minor, mat, parent=None, rot=(0,0,0), maj_seg=128, min_seg=24):
    bpy.ops.mesh.primitive_torus_add(major_radius=major, minor_radius=minor, major_segments=maj_seg, minor_segments=min_seg, location=loc, rotation=rot)
    o = bpy.context.object; o.name = name
    if mat: o.data.materials.append(mat)
    if parent: o.parent = parent
    return o

def add_area(name, loc, energy, size, color, look_at):
    bpy.ops.object.light_add(type='AREA', location=loc)
    o = bpy.context.object; o.name = name
    o.data.energy = energy; o.data.size = size; o.data.color = color
    d = Vector(look_at) - Vector(loc)
    o.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    return o

def import_glb(path):
    if not os.path.exists(path) or os.path.getsize(path) < 10000:
        print(f"ASSET_SKIP_SMALL: {path}", flush=True)
        return []
    try:
        with open(path, "rb") as fh:
            magic = fh.read(4)
        if magic != b"glTF":
            print(f"ASSET_SKIP_NOT_GLB: {path} magic={magic!r}", flush=True)
            return []
    except Exception as e:
        print(f"ASSET_READ_FAIL: {path} {e}", flush=True)
        return []
    try:
        bpy.ops.preferences.addon_enable(module="io_scene_gltf2")
    except Exception:
        pass
    before = set(bpy.data.objects)
    try:
        bpy.ops.import_scene.gltf(filepath=path)
    except Exception as e:
        print(f"GLB_IMPORT_FAILED: {path} -> {e}", flush=True)
        return []
    new = [o for o in bpy.data.objects if o not in before]
    print(f"GLB_IMPORTED: {os.path.basename(path)} objects={len(new)}", flush=True)
    return new


def normalize_group(objs, target_height, center=(0,0,0)):
    if not objs: return
    meshes = [o for o in objs if o.type == 'MESH']
    if not meshes: return
    bpy.context.view_layer.update()
    minv = Vector((1e9,1e9,1e9)); maxv = Vector((-1e9,-1e9,-1e9))
    for o in meshes:
        for corner in o.bound_box:
            w = o.matrix_world @ Vector(corner)
            minv.x = min(minv.x, w.x); minv.y = min(minv.y, w.y); minv.z = min(minv.z, w.z)
            maxv.x = max(maxv.x, w.x); maxv.y = max(maxv.y, w.y); maxv.z = max(maxv.z, w.z)
    height = max(0.001, maxv.z - minv.z)
    scale = target_height / height
    mid = (minv + maxv) * 0.5
    bpy.ops.object.empty_add(type='PLAIN_AXES', location=(0,0,0))
    temp = bpy.context.object
    temp.name = "TempNormalize"
    for o in objs:
        if o.parent is None:
            o.parent = temp
    temp.scale = (scale, scale, scale)
    temp.location = Vector(center) - Vector((mid.x*scale, mid.y*scale, mid.z*scale))
    bpy.context.view_layer.update()
    # apply parent transform to keep simple
    for o in objs:
        try:
            o.parent = None
            o.matrix_world = o.matrix_world.copy()
        except Exception:
            pass
    bpy.data.objects.remove(temp, do_unlink=True)

# Materials
mat_black = mat_principled("BH_Black", base=(0,0,0,1), metallic=0.0, roughness=1.0)
mat_rim = mat_rim("BH_PhotonRim", (0.55,0.8,1.0), 40.0)
mat_disk = bpy.data.materials.new("AccretionPlasma")
mat_disk.use_nodes = True
nt = mat_disk.node_tree
nt.nodes.clear()
out = nt.nodes.new("ShaderNodeOutputMaterial")
texco = nt.nodes.new("ShaderNodeTexCoord")
mapping = nt.nodes.new("ShaderNodeMapping")
noise = nt.nodes.new("ShaderNodeTexNoise")
noise.inputs["Scale"].default_value = 5.0
noise.inputs["Detail"].default_value = 6.0
noise.inputs["Roughness"].default_value = 0.65
try: noise.inputs["Distortion"].default_value = 2.2
except Exception: pass
ramp = nt.nodes.new("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].position = 0.18
ramp.color_ramp.elements[0].color = (0.12,0.01,0.0,1)
ramp.color_ramp.elements[1].position = 0.85
ramp.color_ramp.elements[1].color = (1.0,0.9,0.65,1)
e_mid = ramp.color_ramp.elements.new(0.5)
e_mid.color = (1.0,0.25,0.03,1)
em = nt.nodes.new("ShaderNodeEmission")
em.inputs[1].default_value = 11.0
nt.links.new(texco.outputs["Object"], mapping.inputs["Vector"])
nt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
nt.links.new(noise.outputs["Fac"], ramp.inputs[0])
nt.links.new(ramp.outputs[0], em.inputs[0])
nt.links.new(em.outputs[0], out.inputs[0])

mat_disk_blue = mat_emission("OuterBlueDisk", (0.18,0.35,1.0), 3.0)
mat_einstein = mat_emission("EinsteinRing", (0.65,0.82,1.0), 24.0)
mat_particle_orange = mat_emission("ParticleOrange", (1.0,0.45,0.08), 20.0)
mat_particle_blue = mat_emission("ParticleBlue", (0.25,0.55,1.0), 14.0)
mat_lens_arc = mat_emission("LensArc", (0.7,0.85,1.0), 6.0)

mat_suit = mat_principled("SuitWhite", base=(0.85,0.87,0.9,1), roughness=0.58, metallic=0.0, bump=0.15)
mat_metal = mat_principled("SuitMetal", base=(0.45,0.47,0.52,1), roughness=0.26, metallic=0.92)
mat_orange = mat_principled("SuitOrange", base=(0.9,0.32,0.04,1), roughness=0.42, metallic=0.0, bump=0.08)
mat_joint = mat_principled("SuitJoint", base=(0.02,0.022,0.025,1), roughness=0.8, metallic=0.0)
mat_visor = mat_principled("VisorDark", base=(0.005,0.008,0.015,1), roughness=0.08, metallic=0.2)
mat_glass = mat_glass("HelmetGlass")
mat_chest_light = mat_emission("ChestLight", (0.2,0.65,1.0), 12.0)
mat_force = mat_emission("ForceLines", (1.0,0.25,0.04), 16.0)

# World: HDRI + procedural stars/nebula
world = bpy.data.worlds.new("SpaceWorld")
scene.world = world
world.use_nodes = True
wnt = world.node_tree
wnt.nodes.clear()
wout = wnt.nodes.new("ShaderNodeOutputWorld")

hdr_path = os.path.join(ASSETS, "space_night_1k.hdr")
bg_env = wnt.nodes.new("ShaderNodeBackground")
bg_env.inputs[1].default_value = 0.7
if os.path.exists(hdr_path):
    try:
        env = wnt.nodes.new("ShaderNodeTexEnvironment")
        img = bpy.data.images.load(hdr_path)
        env.image = img
        wnt.links.new(env.outputs["Color"], bg_env.inputs[0])
        print("HDRI_LOADED:", hdr_path, flush=True)
    except Exception as e:
        print("HDRI load failed:", e, flush=True)
else:
    bg_env.inputs[0].default_value = (0.005,0.008,0.02,1)

tc = wnt.nodes.new("ShaderNodeTexCoord")
map_stars = wnt.nodes.new("ShaderNodeMapping")
map_stars.inputs["Scale"].default_value = (1200,1200,1200)
n_stars = wnt.nodes.new("ShaderNodeTexNoise")
n_stars.inputs["Scale"].default_value = 1.0
n_stars.inputs["Detail"].default_value = 0.0
r_stars = wnt.nodes.new("ShaderNodeValToRGB")
r_stars.color_ramp.interpolation = 'CONSTANT'
r_stars.color_ramp.elements[0].position = 0.0
r_stars.color_ramp.elements[0].color = (0,0,0,1)
r_stars.color_ramp.elements[1].position = 0.985
r_stars.color_ramp.elements[1].color = (1,1,1,1)

n_neb = wnt.nodes.new("ShaderNodeTexNoise")
n_neb.inputs["Scale"].default_value = 0.0035
n_neb.inputs["Detail"].default_value = 5.0
r_neb = wnt.nodes.new("ShaderNodeValToRGB")
r_neb.color_ramp.interpolation = 'EASE'
r_neb.color_ramp.elements[0].position = 0.35
r_neb.color_ramp.elements[0].color = (0.004,0.008,0.022,1)
r_neb.color_ramp.elements[1].position = 0.82
r_neb.color_ramp.elements[1].color = (0.06,0.09,0.28,1)

bg_neb = wnt.nodes.new("ShaderNodeBackground")
bg_neb.inputs[1].default_value = 0.14
bg_stars = wnt.nodes.new("ShaderNodeBackground")
bg_stars.inputs[1].default_value = 8.0
addsh = wnt.nodes.new("ShaderNodeAddShader")
wnt.links.new(tc.outputs["Generated"], map_stars.inputs["Vector"])
wnt.links.new(map_stars.outputs["Vector"], n_stars.inputs["Vector"])
wnt.links.new(n_stars.outputs["Fac"], r_stars.inputs[0])
wnt.links.new(tc.outputs["Generated"], n_neb.inputs["Vector"])
wnt.links.new(n_neb.outputs["Fac"], r_neb.inputs[0])
wnt.links.new(r_neb.outputs[0], bg_neb.inputs[0])
wnt.links.new(r_stars.outputs[0], bg_stars.inputs[0])
wnt.links.new(bg_env.outputs[0], addsh.inputs[0])
wnt.links.new(bg_neb.outputs[0], addsh.inputs[1])
addsh2 = wnt.nodes.new("ShaderNodeAddShader")
wnt.links.new(addsh.outputs[0], addsh2.inputs[0])
wnt.links.new(bg_stars.outputs[0], addsh2.inputs[1])
wnt.links.new(addsh2.outputs[0], wout.inputs[0])

# Black hole root
bpy.ops.object.empty_add(type='PLAIN_AXES', location=(0,0,0))
bh_root = bpy.context.object; bh_root.name = "BH_Root"

bh_glb = import_glb(os.path.join(ASSETS, "blackhole.glb"))
if bh_glb:
    normalize_group(bh_glb, 7.0, center=(0,0,0))
    for o in bh_glb:
        o.parent = bh_root
        o.location = (o.location.x, o.location.y, o.location.z)

bh_sphere = add_sphere("BlackHoleSphere", (0,0,0), 2.2, mat_black, parent=bh_root, segments=64, rings=32)
bh_rim = add_sphere("PhotonRingShell", (0,0,0), 2.38, mat_rim, parent=bh_root, segments=64, rings=32)
disk = add_torus("AccretionDisk", (0,0,0), 4.5, 0.35, mat_disk, parent=bh_root, maj_seg=128, min_seg=24)
disk.scale.z = 0.18
disk_outer = add_torus("OuterBlueDisk", (0,0,0), 7.5, 0.5, mat_disk_blue, parent=bh_root, maj_seg=128, min_seg=24)
disk_outer.scale.z = 0.10
einstein = add_torus("EinsteinRing", (0,0,0), 3.0, 0.06, mat_einstein, parent=bh_root, rot=(math.pi/2,0,0), maj_seg=128, min_seg=12)
einstein2 = add_torus("EinsteinRingTilt", (0,0,0), 3.35, 0.04, mat_einstein, parent=bh_root, rot=(math.radians(72), math.radians(18), 0), maj_seg=128, min_seg=12)

# Lensed star arcs around BH
random.seed(7)
arc_parent = bpy.data.objects.new("LensArcs", None)
scene.collection.objects.link(arc_parent)
arc_parent.parent = bh_root
for i in range(18):
    major = random.uniform(2.8, 5.2)
    tilt_x = random.uniform(-1.2, 1.2)
    tilt_y = random.uniform(-1.2, 1.2)
    tilt_z = random.uniform(0, math.tau)
    arc = add_torus(f"LensArc_{i:02d}", (0,0,0), major, 0.008, mat_lens_arc, parent=arc_parent,
                    rot=(tilt_x, tilt_y, tilt_z), maj_seg=96, min_seg=6)
    arc.parent = arc_parent

# Particles
bpy.ops.object.empty_add(type='PLAIN_AXES', location=(0,0,0))
disk_spin = bpy.context.object; disk_spin.name = "DiskSpin"; disk_spin.parent = bh_root

bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.035, location=(0,0,0))
base = bpy.context.object; mesh_o = base.data; bpy.data.objects.remove(base, do_unlink=True)
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.028, location=(0,0,0))
base2 = bpy.context.object; mesh_b = base2.data; bpy.data.objects.remove(base2, do_unlink=True)

for i in range(260):
    mesh = mesh_o if random.random() < 0.7 else mesh_b
    ob = bpy.data.objects.new(f"PlasmaParticle_{i:03d}", mesh)
    scene.collection.objects.link(ob)
    r = random.uniform(2.4, 7.2)
    th = random.uniform(0, math.tau)
    z = random.uniform(-0.18, 0.18)
    ob.location = (r*math.cos(th), r*math.sin(th), z)
    ob.scale = (random.uniform(0.6,1.8),)*3
    if not ob.data.materials:
        ob.data.materials.append(mat_particle_orange if mesh == mesh_o else mat_particle_blue)
    ob.parent = disk_spin

# Astronaut
bpy.ops.object.empty_add(type='PLAIN_AXES', location=(-4,-8,1.5))
astro = bpy.context.object; astro.name = "Astronaut"

astro_glb = []
for candidate in ("xbot.glb", "soldier.glb", "robot.glb", "astronaut.glb", "helmet.glb"):
    astro_glb = import_glb(os.path.join(ASSETS, candidate))
    if astro_glb:
        print("ASTRONAUT_MODEL_USED:", candidate, flush=True)
        break
if astro_glb:
    normalize_group(astro_glb, 1.85, center=(0,0,0.9))
    for o in astro_glb:
        o.parent = astro
        if o.type == 'ARMATURE' and bpy.data.actions:
            try:
                if o.animation_data is None:
                    o.animation_data_create()
                act = bpy.data.actions[0]
                o.animation_data.action = act
                for fc in act.fcurves:
                    try: fc.modifiers.new('CYCLES')
                    except Exception: pass
            except Exception as e:
                print("ACTION_ASSIGN_WARN:", e, flush=True)
else:
    print("ASTRONAUT_FALLBACK: procedural", flush=True)

# Procedural suit layers (augment / fallback)
add_cube("Torso", (0,0,0.55), (0.32,0.20,0.45), mat_suit, parent=astro, bevel=0.04)
if not astro_glb:
    add_sphere("HelmetGlass", (0,0,1.00), 0.30, mat_glass, parent=astro, segments=48, rings=24)
    add_sphere("VisorInner", (0,-0.03,1.00), 0.235, mat_visor, parent=astro, segments=32, rings=16)
    add_torus("HelmetRing", (0,0,0.86), 0.31, 0.03, mat_metal, parent=astro, maj_seg=64, min_seg=12)
add_cube("Backpack", (0,0.22,0.65), (0.30,0.16,0.45), mat_metal, parent=astro, bevel=0.03)
add_cube("ChestPack", (0,-0.22,0.62), (0.20,0.06,0.22), mat_orange, parent=astro, bevel=0.02)
add_cube("ChestLight", (0,-0.26,0.70), (0.08,0.02,0.04), mat_chest_light, parent=astro, bevel=0.0)
for s in (-1,1):
    add_sphere(f"Shoulder_{s}", (s*0.37,0,0.80), 0.12, mat_suit, parent=astro)
    add_cyl(f"UpperArm_{s}", (s*0.44,0,0.65), 0.09, 0.32, (0, s*0.35, 0), mat_suit, parent=astro)
    add_sphere(f"Elbow_{s}", (s*0.48,-0.02,0.47), 0.09, mat_metal, parent=astro)
    add_cyl(f"LowerArm_{s}", (s*0.50,-0.05,0.32), 0.08, 0.30, (0.2, s*0.2, 0), mat_suit, parent=astro)
    add_sphere(f"Glove_{s}", (s*0.52,-0.08,0.17), 0.10, mat_orange, parent=astro)
    add_cyl(f"UpperLeg_{s}", (s*0.14,0,0.05), 0.11, 0.35, (0,0,0), mat_suit, parent=astro)
    add_sphere(f"Knee_{s}", (s*0.14,0,-0.14), 0.10, mat_metal, parent=astro)
    add_cyl(f"LowerLeg_{s}", (s*0.14,0,-0.32), 0.10, 0.35, (0,0,0), mat_suit, parent=astro)
    add_cube(f"Boot_{s}", (s*0.14,-0.06,-0.52), (0.14,0.22,0.10), mat_joint, parent=astro, bevel=0.02)
add_cube("Hip", (0,0,0.22), (0.28,0.18,0.18), mat_metal, parent=astro, bevel=0.03)

# Force lines
bpy.ops.object.empty_add(type='PLAIN_AXES', location=(0,0,0))
force_root = bpy.context.object; force_root.name = "ForceLinesRoot"
force_lines = []
for i in range(6):
    ang = i * math.pi / 3
    x = 0.35 * math.cos(ang); y = 0.35 * math.sin(ang)
    ob = add_cyl(f"ForceLine_{i}", (x, y, 0.55), 0.012, 1.8, (0,0,0), mat_force, parent=force_root)
    ob.hide_render = True
    force_lines.append(ob)

# Lights
bpy.ops.object.light_add(type='SUN', location=(0,0,10))
sun = bpy.context.object; sun.name = "SunKey"
sun.data.energy = 2.5; sun.data.color = (0.75,0.85,1.0)
sun.rotation_euler = (math.radians(52), 0, math.radians(28))
add_area("DiskGlow", (0,-7,2.5), 2600, 9, (1.0,0.42,0.12), (0,0,0))
add_area("RimBlue", (-6,5,5), 950, 7, (0.20,0.42,1.0), (-1,-2,1))
add_area("FillSoft", (5,-4,4), 650, 8, (0.65,0.8,1.0), (0,0,0.5))

# Camera
bpy.ops.object.camera_add(location=(-6.5,-12,2.8))
cam = bpy.context.object; cam.name = "MainCamera"; cam.data.lens = 35
scene.camera = cam
bpy.ops.object.empty_add(type='PLAIN_AXES', location=(0,0,0))
target = bpy.context.object; target.name = "CamTarget"
con = cam.constraints.new(type='TRACK_TO'); con.target = target
con.track_axis = 'TRACK_NEGATIVE_Z'; con.up_axis = 'UP_Y'

def key_cam(frame, loc, tgt, interp='BEZIER'):
    set_new_interp(interp)
    cam.location = loc; cam.keyframe_insert(data_path="location", frame=frame)
    target.location = tgt; target.keyframe_insert(data_path="location", frame=frame)

def key_obj(obj, frame, loc=None, scale=None, rot=None, interp='BEZIER'):
    set_new_interp(interp)
    if loc is not None:
        obj.location = loc; obj.keyframe_insert(data_path="location", frame=frame)
    if scale is not None:
        obj.scale = scale; obj.keyframe_insert(data_path="scale", frame=frame)
    if rot is not None:
        obj.rotation_euler = rot; obj.keyframe_insert(data_path="rotation_euler", frame=frame)

# Scene 1: 1-120
key_cam(1, (-6.5,-12,2.8), (-1.5,-3,1.0))
key_cam(60, (-5.8,-11,2.4), (-1.2,-2.8,1.0))
key_cam(120, (-5.2,-10,2.0), (-1.0,-2.5,1.0), 'CONSTANT')
key_obj(bh_root, 1, loc=(0,0,0), scale=(1,1,1))
key_obj(bh_root, 120, loc=(0,0,0), scale=(1,1,1), interp='CONSTANT')
key_obj(astro, 1, loc=(-4,-8,1.5), scale=(1,1,1))
key_obj(astro, 120, loc=(-4,-8,1.5), scale=(1,1,1), interp='CONSTANT')

# Scene 2: 121-270 orbit around BH
R = 9.0
for idx, f in enumerate([121,150,180,210,240,270]):
    ang = math.radians(-35 + (70 * idx / 5.0))
    cam_loc = (R*math.sin(ang), -R*math.cos(ang), 2.6)
    key_cam(f, cam_loc, (0,0,0.5), 'CONSTANT' if f == 270 else 'BEZIER')
key_obj(bh_root, 121, loc=(0,0,0), scale=(1,1,1))
key_obj(astro, 121, loc=(-4,-8,1.5), scale=(1,1,1))

# Scene 3: 271-420 approach horizon
key_cam(271, (-3.0,-8.0,1.8), (-1.0,-2.0,0.8))
key_cam(330, (-1.5,-5.5,1.2), (0,-1,0.5))
key_cam(390, (-0.5,-3.2,0.6), (0,0,0.2))
key_cam(420, (0,-2.2,0.3), (0,0,0), 'CONSTANT')
key_obj(bh_root, 271, loc=(0,0,0), scale=(1,1,1), interp='CONSTANT')
key_obj(astro, 271, loc=(-4,-8,1.5), scale=(1,1,1))
key_obj(astro, 340, loc=(-2.2,-5.0,1.0), scale=(0.9,0.9,0.9))
key_obj(astro, 390, loc=(0,-2.0,0.5), scale=(0.8,0.8,0.8))
key_obj(astro, 410, loc=(0,-0.8,0.2), scale=(0.01,0.01,0.01))
key_obj(astro, 420, loc=(0,-0.8,0.2), scale=(0.01,0.01,0.01), interp='CONSTANT')

# Scene 4: 421-630 small BH + spaghettification
key_obj(bh_root, 420, loc=(0,0,0), scale=(1,1,1), interp='CONSTANT')
key_obj(bh_root, 421, loc=(-2.5,0,0), scale=(0.25,0.25,0.25))
key_obj(bh_root, 630, loc=(-2.5,0,0), scale=(0.25,0.25,0.25), interp='CONSTANT')
key_cam(421, (2.5,-5.0,1.5), (-1.0,-0.3,0.5))
key_cam(520, (1.8,-4.2,1.2), (-1.0,-0.2,0.5))
key_cam(630, (1.2,-3.8,1.0), (-1.0,0.0,0.5), 'CONSTANT')
key_obj(astro, 421, loc=(0,-2,0.5), scale=(1,1,1))
key_obj(astro, 520, loc=(0,-1.7,0.5), scale=(0.6,1.8,0.6))
key_obj(astro, 630, loc=(0,-1.4,0.5), scale=(0.4,2.4,0.4), interp='CONSTANT')
for ob in force_lines:
    ob.hide_render = True
    set_new_interp('CONSTANT')
    ob.keyframe_insert(data_path="hide_render", frame=420)
    ob.hide_render = False; ob.keyframe_insert(data_path="hide_render", frame=421)
    ob.hide_render = False; ob.keyframe_insert(data_path="hide_render", frame=630)
    ob.hide_render = True; ob.keyframe_insert(data_path="hide_render", frame=631)
set_new_interp('BEZIER')
key_obj(force_root, 421, loc=(0,-1.7,0.5), scale=(1,1,1))
key_obj(force_root, 520, loc=(0,-1.7,0.5), scale=(1,1.8,1))
key_obj(force_root, 630, loc=(0,-1.7,0.5), scale=(1,2.4,1), interp='CONSTANT')

# Scene 5: 631-780 supermassive
key_obj(bh_root, 631, loc=(0,0,0), scale=(2.2,2.2,2.2))
key_obj(bh_root, 780, loc=(0,0,0), scale=(2.2,2.2,2.2), interp='CONSTANT')
key_cam(631, (-9,-16,4.5), (0,0,0))
key_cam(700, (-7,-14,4.0), (0,0,0))
key_cam(780, (-5,-12,3.5), (0,0,0), 'CONSTANT')
key_obj(astro, 631, loc=(-5,-8,1.0), scale=(0.25,0.25,0.25))
key_obj(astro, 780, loc=(-5,-8,1.0), scale=(0.25,0.25,0.25), interp='CONSTANT')

# Scene 6: 781-900 pullback + disappear
key_cam(781, (-5,-12,3.5), (0,0,0))
key_cam(840, (-10,-20,6.0), (0,0,0))
key_cam(900, (-16,-30,10.0), (0,0,0))
key_obj(bh_root, 781, loc=(0,0,0), scale=(2.2,2.2,2.2))
key_obj(bh_root, 900, loc=(0,0,0), scale=(2.2,2.2,2.2))
key_obj(astro, 781, loc=(-5,-8,1.0), scale=(0.25,0.25,0.25))
key_obj(astro, 820, loc=(0,-1,0.3), scale=(0.01,0.01,0.01))
key_obj(astro, 900, loc=(0,-1,0.3), scale=(0.01,0.01,0.01))

# Disk and arcs rotation
set_new_interp('LINEAR')
disk.rotation_euler.z = 0.0; disk.keyframe_insert(data_path="rotation_euler", frame=1)
disk.rotation_euler.z = math.tau; disk.keyframe_insert(data_path="rotation_euler", frame=900)
disk_outer.rotation_euler.z = 0.0; disk_outer.keyframe_insert(data_path="rotation_euler", frame=1)
disk_outer.rotation_euler.z = -math.tau*0.5; disk_outer.keyframe_insert(data_path="rotation_euler", frame=900)
disk_spin.rotation_euler.z = 0.0; disk_spin.keyframe_insert(data_path="rotation_euler", frame=1)
disk_spin.rotation_euler.z = math.tau; disk_spin.keyframe_insert(data_path="rotation_euler", frame=900)
arc_parent.rotation_euler.z = 0.0; arc_parent.keyframe_insert(data_path="rotation_euler", frame=1)
arc_parent.rotation_euler.z = math.tau*0.25; arc_parent.keyframe_insert(data_path="rotation_euler", frame=900)

# Compositor (Blender 5.3 safe; skips gracefully if API unavailable)
try:
    comp_tree = None
    if hasattr(scene, "compositing_node_group"):
        ng = scene.compositing_node_group
        if ng is None:
            ng = bpy.data.node_groups.new("Compositor", "CompositorNodeTree")
            scene.compositing_node_group = ng
        has_out = False
        try:
            for it in ng.interface.items_tree:
                if getattr(it, "in_out", None) == "OUTPUT":
                    has_out = True
        except Exception:
            pass
        if not has_out:
            try:
                ng.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
            except Exception:
                pass
        comp_tree = ng
    elif hasattr(scene, "node_tree") and hasattr(scene, "use_nodes"):
        scene.use_nodes = True
        comp_tree = scene.node_tree

    if comp_tree is not None:
        for n in list(comp_tree.nodes):
            comp_tree.nodes.remove(n)
        rl = comp_tree.nodes.new("CompositorNodeRLayers")
        glare = comp_tree.nodes.new("CompositorNodeGlare")
        try: glare.glare_type = "FOG_GLOW"
        except Exception: pass
        try: glare.quality = "HIGH"
        except Exception: pass
        try: glare.threshold = 1.0
        except Exception: pass
        try: glare.size = 7
        except Exception: pass
        try: glare.mix = -0.75
        except Exception: pass
        try:
            glare.inputs[1].default_value = "Fog Glow"
            glare.inputs[2].default_value = "High"
            glare.inputs[3].default_value = 1.0
            glare.inputs[7].default_value = 0.25
        except Exception:
            pass

        out_node = None
        for tname in ("NodeGroupOutput", "CompositorNodeComposite"):
            try:
                out_node = comp_tree.nodes.new(tname)
                break
            except Exception:
                continue

        if out_node is not None:
            try:
                comp_tree.links.new(rl.outputs["Image"], glare.inputs[0])
                comp_tree.links.new(glare.outputs[0], out_node.inputs[0])
                scene.render.use_compositing = True
                print("COMPOSITOR_READY", flush=True)
            except Exception as e:
                print("COMPOSITOR_LINK_WARN:", e, flush=True)
                scene.render.use_compositing = False
        else:
            print("COMPOSITOR_NO_OUTPUT_NODE", flush=True)
            scene.render.use_compositing = False
    else:
        print("COMPOSITOR_UNAVAILABLE", flush=True)
        scene.render.use_compositing = False
except Exception as e:
    print("COMPOSITOR_SKIPPED:", e, flush=True)
    try:
        scene.render.use_compositing = False
    except Exception:
        pass

import traceback
try:
    for f in range(a.start, a.end + 1):
        path = os.path.join(OUT, f"f_{f:04d}.png")
        if os.path.exists(path) and os.path.getsize(path) > 1000:
            print(f"SKIP_EXISTING {f}", flush=True)
            continue
        scene.frame_set(f)
        scene.render.filepath = path
        bpy.ops.render.render(write_still=True)
        print(f"RENDERED {f}", flush=True)

    expected = a.end - a.start + 1
    range_count = sum(
        1 for f in range(a.start, a.end + 1)
        if os.path.exists(os.path.join(OUT, f"f_{f:04d}.png"))
        and os.path.getsize(os.path.join(OUT, f"f_{f:04d}.png")) > 1000
    )
    print(f"RANGE_FRAMES={range_count} EXPECTED={expected}", flush=True)
    if range_count < expected:
        raise RuntimeError(f"Missing frames: expected {expected}, got {range_count}")
    print("BLACKHOLE_DONE", flush=True)
except Exception:
    traceback.print_exc()
    raise
