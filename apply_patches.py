"""Applies the AutoTube fixes. Backs up every file first and restores it if the patch breaks syntax."""
import py_compile
import sys
import time
from pathlib import Path

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
STAMP = time.strftime("%Y%m%d_%H%M%S")

PIPE_BLOCK = '''# --- viral overrides (added by fix_autotube.ps1) ---
try:
    import viral_overrides as _vo
    call_llm = _vo.call_llm
    build_prompt = _vo.build_prompt
    FORMATS = _vo.FORMATS
except Exception as _ex:
    print("[autotube] viral_overrides not loaded:", _ex, flush=True)


'''

IMGS_BLOCK = '''

# --- free-tier pacing (added by fix_autotube.ps1) ---
_orig_poll = pollinations
_last_poll = [0.0]


def pollinations(plan, b, ratio, ref):
    gap = float(os.getenv("POLLINATIONS_GAP", "46"))
    wait = _last_poll[0] + gap - time.time()
    if wait > 0:
        log(f"pollinations pacing: waiting {wait:.0f}s (free tier allows 1 image per 45s)")
        time.sleep(wait)
    try:
        return _orig_poll(plan, b, ratio, ref)
    finally:
        _last_poll[0] = time.time()


PROVIDERS["pollinations"] = pollinations
'''


def patch(fname, edits, block=None, block_before=None, marker=""):
    p = ROOT / fname
    if not p.exists():
        print("  [skip] %s not found" % fname)
        return
    raw = p.read_bytes()
    enc = "utf-8"
    try:
        text = raw.decode(enc)
    except UnicodeDecodeError:
        enc = "latin-1"
        text = raw.decode(enc)
    if marker and marker in text:
        print("  [ok]   %s already patched" % fname)
        return
    for old, new, label in edits:
        if old in text:
            text = text.replace(old, new, 1)
            print("  [ok]   %s: %s" % (fname, label))
        else:
            print("  [WARN] %s: target not found for '%s'" % (fname, label))
    if block is not None:
        if block_before:
            if block_before in text:
                text = text.replace(block_before, block + block_before, 1)
                print("  [ok]   %s: overrides added" % fname)
            else:
                print("  [WARN] %s: main() marker not found, overrides NOT added" % fname)
        else:
            text = text.rstrip("\n") + "\n" + block
            print("  [ok]   %s: overrides added" % fname)
    p.with_name(p.name + ".bak-viral-" + STAMP).write_bytes(raw)
    p.write_bytes(text.encode(enc))
    try:
        py_compile.compile(str(p), doraise=True)
    except Exception as ex:
        print("  [ERR]  %s broke after patching, restoring backup: %s" % (fname, ex))
        p.write_bytes(raw)


patch(
    "pipeline.py",
    [(
        'final = OUT / f"{dt.date.today().isoformat()}.mp4"',
        'final = OUT / f"{dt.datetime.now().strftime(\'%Y-%m-%d_%H%M\')}.mp4"',
        "unique video file name per run (3 runs/day no longer overwrite each other)",
    )],
    block=PIPE_BLOCK,
    block_before='if __name__ == "__main__":',
    marker="viral_overrides",
)

patch(
    "story_imgs.py",
    [
        ("for attempt in range(2):", "for attempt in range(3):", "3 tries per provider"),
        ('if "429" in msg or "quota" in msg.lower() or "no HF_TOKEN" in msg:',
         'if "429" in msg or "403" in msg or "quota" in msg.lower() or "no HF_TOKEN" in msg:',
         "skip a provider at once on 403 / 429"),
        ("time.sleep(8)", 'time.sleep(50 if ("402" in msg or "FREE_LIMIT" in msg) else 8)',
         "wait out the 45s Pollinations free limit"),
    ],
    block=IMGS_BLOCK,
    marker="_orig_poll",
)
print("  done")