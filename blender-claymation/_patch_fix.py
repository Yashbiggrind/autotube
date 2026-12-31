import re
from pathlib import Path

skill = Path(r"C:\Users\Vansh\AutoTube\blender-claymation")
files = [skill / "scripts" / "claylib.py", skill / "examples" / "igloo.py"]

# Blender 5.0+ uses 'BLENDER_EEVEE' (not 'BLENDER_EEVEE_NEXT')
ENGINE_ID = "BLENDER_EEVEE"

for f in files:
    if not f.exists():
        print(f"SKIP (missing): {f.name}")
        continue
    src = f.read_text(encoding="utf-8")
    changes = []

    # 1. Swap engine from CYCLES to BLENDER_EEVEE
    new_src = re.sub(r"(\.engine\s*=\s*)(['\"])CYCLES\2", r"\1\2" + ENGINE_ID + r"\2", src)
    if new_src != src:
        changes.append(f"engine: CYCLES→{ENGINE_ID}")
    src = new_src

    # 2. Convert cycles.samples → eevee.taa_render_samples
    new_src = re.sub(r"\.cycles\.samples(\s*=\s*\d+)", r".eevee.taa_render_samples\1", src)
    if new_src != src:
        changes.append("samples: cycles → eevee.taa_render_samples")
    src = new_src

    # 3. If igloo.py has no engine line, inject one after imports
    if f.name == "igloo.py" and "engine" not in src:
        m = list(re.finditer(r"^import .*$|^from .*$", src, re.MULTILINE))
        if m:
            idx = m[-1].end()
            inject = f"\n\nimport bpy\nbpy.context.scene.render.engine = '{ENGINE_ID}'\nbpy.context.scene.eevee.taa_render_samples = 64\ntry:\n    bpy.context.scene.eevee.use_sss = True\nexcept Exception: pass\ntry:\n    bpy.context.scene.eevee.use_gtao = True\nexcept Exception: pass\n"
            src = src[:idx] + inject + src[idx:]
            changes.append("injected EEVEE + SSS + AO defaults")

    if changes:
        f.write_text(src, encoding="utf-8")
        print(f"PATCHED {f.name}: " + "; ".join(changes))
    else:
        print(f"NO CHANGE {f.name}")