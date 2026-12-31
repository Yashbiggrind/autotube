import bpy
scene = bpy.context.scene

# Engine + SSS explicitly
scene.render.engine = 'BLENDER_EEVEE'
scene.eevee.taa_render_samples = 16
try: scene.eevee.use_sss = True
except Exception: pass
try: scene.eevee.use_gtao = True
except Exception: pass

# Resolution: small + fast
scene.render.resolution_x = 540
scene.render.resolution_y = 960
scene.render.resolution_percentage = 100

# Clear scene
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)

# One clay sphere (subsurface scattering)
bpy.ops.mesh.primitive_uv_sphere_add(radius=1, location=(0, 0, 0))
ball = bpy.context.object
mat = bpy.data.materials.new(name="ClaySkin")
mat.use_nodes = True
bsdf = mat.node_tree.nodes.get("Principled BSDF")
if bsdf:
    bsdf.inputs["Base Color"].default_value = (0.94, 0.75, 0.62, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.55
    # Subsurface (works in Eevee Next / Blender 5.x)
    if "Subsurface Weight" in bsdf.inputs:
        bsdf.inputs["Subsurface Weight"].default_value = 0.4
        bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.4, 0.2)
    elif "Subsurface" in bsdf.inputs:
        bsdf.inputs["Subsurface"].default_value = 0.4
ball.data.materials.append(mat)

# Camera
bpy.ops.object.camera_add(location=(0, -5, 0), rotation=(1.5708, 0, 0))
scene.camera = bpy.context.object

# Sun light
bpy.ops.object.light_add(type='SUN', location=(3, -3, 5))
bpy.context.object.data.energy = 3.0

# Render 1 frame
scene.frame_set(1)
scene.render.filepath = r"C:\Users\Vansh\AutoTube\blender-claymation\TEST\frame_0001.png"
import os
os.makedirs(os.path.dirname(scene.render.filepath), exist_ok=True)
bpy.ops.render.render(write_still=True)
print("SMOKE_TEST_DONE", scene.render.filepath, flush=True)