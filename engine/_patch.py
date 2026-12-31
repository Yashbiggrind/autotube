from pathlib import Path
import re

core_path = Path(r'C:\Users\Vansh\AutoTube\engine\core.py')
scenes_path = Path(r'C:\Users\Vansh\AutoTube\engine\scenes.py')

core = core_path.read_text(encoding='utf-8')
scenes = scenes_path.read_text(encoding='utf-8')

# --- CORE.PY PATCHES ---
# 1. Make the specular highlight sharper and brighter (Plastic look)
core = re.sub(
    r"col \+= \(\(h \*\* \d+\) \* spec \* \d+\)\[..., None\]",
    "col += ((h ** 8) * spec * 220)[..., None]",
    core
)
# 2. Increase shading contrast for a more 'sculpted' look
core = re.sub(
    r"shade = \d\.\d+ \+ \d\.\d+ \* lam",
    "shade = 0.35 + 0.75 * lam",
    core
)

# --- SCENES.PY PATCHES ---
# 3. Stronger Vignette for that cinematic focus
scenes = re.sub(
    r"vignette\(ctx, \d\.\d+\)",
    "vignette(ctx, 0.72)",
    scenes
)
# 4. Reduce character scale to show torso and gestures
scenes = re.sub(
    r"R = \d\.\d+ \* H",
    "R = 0.095 * H",
    scenes
)
# 5. Fix character Y position to keep face in upper third
scenes = re.sub(
    r"draw_character\(ctx, img, W / 2, \d\.\d+ \* H",
    "draw_character(ctx, img, W / 2, 0.33 * H",
    scenes
)
# 6. Move props to safe zones (out of character's face/body)
scenes = re.sub(
    r"slots = \[.*?\]",
    "slots = [(0.16, 0.13), (0.84, 0.13), (0.16, 0.28), (0.84, 0.28)]",
    scenes
)
# 7. Stagger chips to avoid collisions
scenes = re.sub(
    r"CHIP_SLOTS = \[.*?\]",
    "CHIP_SLOTS = [(0.5, 0.055), (0.25, 0.13), (0.75, 0.13)]",
    scenes
)
# 8. Replace the 'room' background with a gradient void
room_bg_replacement = '''
        elif kind == "room":
            # Clinical Teal/Mint Gradient Void
            img = vgradient(ctx, bgr(6, 24, 40), bgr(12, 96, 112)).copy()
            # Add a subtle grid pattern for depth
            grid = ctx.cached(("grid", W, H), lambda: _grid(ctx))
            dy = int((t * 30 * U) % (90 * U))
            img = cv2.add(img, np.roll(grid, dy, axis=0))
'''
# This is a simplified replacement for the long 'room' block.
# We find the entire block and replace it.
scenes = re.sub(
    r"        else:\n            # Default 'room' background\n            img = vgradient.*?return cv2.GaussianBlur.*?",
    room_bg_replacement + "            return cv2.GaussianBlur(img, (0, 0), max(2.0, 12 * U))",
    scenes,
    flags=re.DOTALL
)

core_path.write_text(core, encoding='utf-8')
scenes_path.write_text(scenes, encoding='utf-8')
print("Patches applied.")