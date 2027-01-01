import re, pathlib, sys

p = pathlib.Path("scenes/blackhole_3d.py")
s = p.read_text(encoding="utf-8")

# --- A) robust import_glb (size + GLB magic check) ---
a = s.find("def import_glb(path):")
b = s.find("def normalize_group(", a)
if a != -1 and b != -1:
    new_import = '''def import_glb(path):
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


'''
    s = s[:a] + new_import + s[b:]

# --- B) prefer reliable animated GLBs ---
s = s.replace(
    'for candidate in ("astronaut.glb", "xbot.glb", "robot.glb", "helmet.glb"):',
    'for candidate in ("xbot.glb", "soldier.glb", "robot.glb", "astronaut.glb", "helmet.glb"):'
)

# --- C) replace compositor block with Blender 5.3-safe try/except ---
start_marker = "# Compositor"
if start_marker in s:
    c_start = s.find(start_marker)
else:
    c_start = s.find("scene.use_nodes = True")

end_marker = "import traceback"
c_end = s.find(end_marker, c_start) if c_start != -1 else -1
if c_start != -1 and c_end != -1:
    new_comp = '''# Compositor (Blender 5.3 safe; skips gracefully if API unavailable)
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

'''
    s = s[:c_start] + new_comp + s[c_end:]

# --- D) render loop: skip existing frames, verify range count ---
r_start = s.find("import traceback")
if r_start != -1:
    new_loop = '''import traceback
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
'''
    s = s[:r_start] + new_loop

p.write_text(s, encoding="utf-8")
print("PATCHED_SCENE_OK")