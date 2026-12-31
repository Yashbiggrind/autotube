import re
from pathlib import Path

skill = Path(r"C:\Users\Vansh\AutoTube\blender-claymation")
files = [skill / "scripts" / "claylib.py", skill / "examples" / "igloo.py"]

for f in files:
    if not f.exists():
        print(f"SKIP (missing): {f.name}")
        continue
    src = f.read_text(encoding="utf-8")
    bak = f.with_suffix(f.suffix + ".orig")
    if not bak.exists():
        bak.write_text(src, encoding="utf-8")
        print(f"BACKUP: {bak.name}")
    
    changes = []
    
    # 1. Swap engine from CYCLES to BLENDER_EEVEE_NEXT (both string forms)
    new_src = re.sub(r"(\.engine\s*=\s*)(['\"])CYCLES\2", r"\1\2BLENDER_EEVEE_NEXT\2", src)
    if new_src != src:
        changes.append("engine: CYCLES→BLENDER_EEVEE_NEXT")
    src = new_src
    
    # 2. Convert cycles.samples → eevee.taa_render_samples
    new_src = re.sub(r"\.cycles\.samples(\s*=\s*\d+)", r".eevee.taa_render_samples\1", src)
    if new_src != src:
        changes.append("samples: cycles → eevee.taa_render_samples")
    src = new_src
    
    # 3. If igloo.py has no engine line, prepend one after imports
    if f.name == "igloo.py" and "engine" not in src:
        # Try to insert after last import
        m = list(re.finditer(r"^import .*$|^from .*$", src, re.MULTILINE))
        if m:
            idx = m[-1].end()
            inject = "\n\nimport bpy\nbpy.context.scene.render.engine = 'BLENDER_EEVEE_NEXT'\nbpy.context.scene.eevee.taa_render_samples = 64\ntry:\n    bpy.context.scene.eevee.use_sss = True\nexcept Exception: pass\ntry:\n    bpy.context.scene.eevee.use_gtao = True\nexcept Exception: pass\n"
            src = src[:idx] + inject + src[idx:]
            changes.append("injected EEVEE + SSS + AO defaults")
    
    if changes:
        f.write_text(src, encoding="utf-8")
        print(f"PATCHED {f.name}: " + "; ".join(changes))
    else:
        print(f"NO CHANGE {f.name}")