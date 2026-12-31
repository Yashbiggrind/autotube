#!/usr/bin/env python3
"""Adds the v2 visuals (AI images + animated graphics) to YOUR current pipeline.py.

    python install_v2.py

Safe to run twice. Makes a backup first (pipeline.py.bak-v2) and keeps all your own edits
(Gemini model fixes, indentation fixes, etc). If anything looks wrong it restores the backup.
"""
import ast
import re
import shutil
import sys
from pathlib import Path

P = Path(__file__).parent / "pipeline.py"
BACKUP = P.with_name("pipeline.py.bak-v2")
MARK = "# ===== AutoTube v2 hooks ====="

HOOKS = f'''
{MARK}
import visuals as _v2

_orig_build_prompt = build_prompt


def build_prompt(*args, **kwargs):
    return _orig_build_prompt(*args, **kwargs) + _v2.STYLE_RULES


_orig_build_video = build_video


def build_video(plan):
    _v2.enrich_plan(plan, call_llm)
    return _orig_build_video(plan)
# ===== end AutoTube v2 hooks =====

'''


def fail(msg):
    print("\nSTOPPED:", msg)
    print("Nothing was changed. Send your pipeline.py to Claude and it will be patched directly.")
    sys.exit(1)


def main():
    if not P.exists():
        fail("pipeline.py not found next to this script.")
    src = P.read_text(encoding="utf-8")
    if MARK in src:
        print("Already installed. Nothing to do.")
        return
    for needle in ("def build_prompt(", "def build_video(", "def call_llm("):
        if needle not in src:
            fail(f"could not find `{needle}` in pipeline.py")
    if "enumerate(zip(scenes, voices, durs))" not in src:
        fail("the scene loop in build_video looks different from what this patch expects.")

    pat = re.compile(r"""fetch_clip\(\s*sc\[(["'])visual_query\1\]\s*,\s*(WORK\s*/\s*f(["'])clip_\{i\}\.mp4\3)\s*,\s*used\s*\)""")
    m = pat.search(src)
    if not m:
        fail("could not find the fetch_clip(...) call inside build_video.")
    new = src[: m.start()] + f"_v2.make_clip(sc, {m.group(2)}, used, fetch_clip, d + PAD, i)" + src[m.end():]

    guard = new.rfind('if __name__ == "__main__":')
    if guard == -1:
        guard = new.rfind("if __name__ == '__main__':")
    new = (new[:guard] + HOOKS.lstrip("\n") + "\n\n" + new[guard:]) if guard != -1 else new.rstrip() + "\n\n" + HOOKS

    try:
        ast.parse(new)
    except SyntaxError as ex:
        fail(f"patched file would have a syntax error ({ex}).")

    shutil.copy(P, BACKUP)
    P.write_text(new, encoding="utf-8")
    print("Installed. Backup saved as", BACKUP.name)
    print("""
Next steps:
  1. pip install -r requirements.txt          (adds pillow + numpy)
  2. python visuals.py --preview              (renders sample animated graphics, no keys needed)
  3. python pipeline.py --demo                (full test video)
  4. In .env, switch to the curiosity niche (see .env.example) for Zack-D-style topics.
""")


if __name__ == "__main__":
    main()
