"""Generate the gap-fill art set: one subject per image, one shared style bible.

Every job writes its prompt to assets/artifacts/raw/gapfill/prompts/<id>.md
and its output to assets/artifacts/raw/gapfill/<id>.png, so the model output
stays traceable (raw/ is never edited).

Jobs run a few at a time; the model is slow enough that serial generation
would dominate the wall clock.
"""

import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

RAW = "assets/artifacts/raw/gapfill"
PROMPTS = os.path.join(RAW, "prompts")
os.makedirs(PROMPTS, exist_ok=True)

BOSS_REF = "assets/artifacts/raw/task005/boss_overseer.png"

# ------------------------------------------------------------------ styles

STYLE_16 = (
    "Style: 16-bit pixel art, chunky square pixels, hard edges, limited palette, "
    "crisp dark navy outlines, no anti-aliasing, no gradients."
)

SINGLE = (
    "Pixel-art game asset: ONE single {kind} ALONE at the centre of a solid pure "
    "magenta (#FF00FF) background.\n\n"
    "Subject: {desc}\n\n"
    "The subject fills about 70 percent of the frame, centred, with wide flat "
    "magenta margins on all four sides. Nothing else in frame: no panel, no plate, "
    "no badge, no frame, no ground plane, no cast shadow, no words, no letters, no "
    "numbers, no watermark.\n\n"
    "{style}\n\n"
    "Strict: exactly one subject as described, centred on flat pure magenta. "
    "No text, labels, panels, frames or grid lines."
)

ICON = (
    "Pixel-art game UI icon: ONE single {kind} ALONE at the centre of a solid pure "
    "magenta (#FF00FF) background.\n\n"
    "Symbol: {desc}\n\n"
    "The symbol fills about 70 percent of the frame, centred, with wide flat "
    "magenta margins. Nothing else in frame: no panel, no plate, no badge, no "
    "frame, no ground plane, no cast shadow, no words, no letters, no numbers, "
    "no watermark.\n\n"
    "{style}\n\n"
    "Strict: exactly one symbol as described, centred on flat pure magenta. "
    "No text, labels, panels, frames or grid lines."
)

ICON_BONE = (
    "COLOUR RULE: this symbol uses ONLY bone-white / pale ivory with a cyan-blue "
    "outline and at most ONE small cyan-blue accent. No red, orange, gold or "
    "yellow anywhere in the frame.\n\n"
)

# -------------------------------------------------------------------- jobs

JOBS = []


def job(job_id, prompt, size="1024x1024", ref=None, quality="high"):
    JOBS.append({"id": job_id, "prompt": prompt, "size": size, "ref": ref,
                 "quality": quality})


# --- A group: active skill icons -----------------------------------------

ACTIVE = [
    ("returning_blades",
     "TWO curved steel-blue throwing blades with sharp tips and warm gold "
     "highlights along their cutting edges, crossing in an X, one spinning "
     "clockwise and the other counter-clockwise. Steel blue bodies, gold edges."),
    ("chain_lightning",
     "ONE jagged zig-zag electric bolt standing upright, bright cyan-white hot "
     "core with a pale blue fringe, forking into two short branches near the "
     "top. A lightning bolt, nothing else."),
    ("scorching_field",
     "a RING of orange-red flame tongues licking upward off a thin scorched "
     "dark-orange ground ellipse, two tiny ember sparks above the ring. A "
     "circular fire ring on the ground - no torches, no candles, no poles."),
    ("stinger_swarm",
     "THREE small honey-yellow bees in a tight triangular cluster, dark brown "
     "banded abdomens, tiny pale translucent wings, needle stingers pointing "
     "outward. Clearly insects - not flames, not a cross."),
    ("frost_nova",
     "an expanding RING of pale ice-blue crystal shards around a white-blue "
     "hollow core, six sharp ice points radiating outward like a snowflake "
     "star, a few white frost specks."),
    ("blood_scythe",
     "a crimson blood-red crescent scythe blade with a deep red core and a "
     "bright scarlet cutting edge, plus a short bone-white handle stub at the "
     "lower end."),
]

PASSIVE = [
    ("swift_stride",
     "a bone-white side-view boot tilted forward mid-stride, with two short "
     "cyan motion streaks trailing behind the heel."),
    ("bloodline",
     "a bone-white teardrop droplet hanging above a single jagged cyan "
     "heartbeat pulse line."),
    ("scavenging_intuition",
     "a bone-white three-pronged hooked grapple pick with a round cyan gem "
     "seated in the curve of the hook."),
    ("swift_casting",
     "a bone-white upright rune tablet - a small carved stone slab - with a "
     "cyan swirl of two curling runes spiralling around it."),
    ("fatal_weakness",
     "a cyan crosshair reticle (four short ticks around a broken ring) centred "
     "on a bone-white cracked stone with a sharp fault line through it."),
    ("sharpening",
     "a bone-white rectangular whetstone with a sharp steel blade laid across "
     "its top, two tiny cyan sparks where blade meets stone."),
]

for icon_id, desc in ACTIVE:
    job(f"icon_{icon_id}",
        ICON.format(kind="skill icon", desc=desc, style=STYLE_16))

for icon_id, desc in PASSIVE:
    job(f"icon_{icon_id}",
        ICON_BONE + ICON.format(kind="trait icon", desc=desc, style=STYLE_16))

# --- B group: spell / gameplay sprites -------------------------------------

FX = [
    ("blade", "spell sprite",
     "a single curved steel-blue throwing blade with a bright warm-gold cutting "
     "edge, spinning, one short white speed streak behind it, faint pale-blue "
     "glow."),
    ("scythe", "spell sprite",
     "a crimson blood-red crescent slash arc of a scythe, deep red core, "
     "scarlet outer edge, a thin trailing red smear."),
    ("frost", "spell sprite",
     "an expanding ring of pale ice-blue crystal shards around a white-blue "
     "hollow core, six sharp ice points, small white frost specks."),
    ("sand_arc", "spell sprite",
     "a low crescent arc of glowing orange-red embers and sand sparks skimming "
     "along the ground, hot yellow-white core fading to dark orange at the "
     "tips."),
    ("dust", "effect sprite",
     "a compact billowing cloud of pale warm sand beige and light cream dust, "
     "slightly translucent at the ragged edges, a few tiny loose sand grains "
     "scattering off to one side."),
    ("rock", "projectile sprite",
     "a rough angular grey-brown rock chunk in flight, chipped facets lit warm "
     "on one side and shadowed dusk blue-grey on the other, a short pale dust "
     "streak trailing behind it."),
    ("stinger", "projectile sprite",
     "a compact honey-yellow wasp with a dark brown banded abdomen, a sharp "
     "needle stinger at the rear, two tiny pale translucent wings spread, one "
     "angry dark eye, small dark legs tucked under."),
]

for fx_id, kind, desc in FX:
    job(f"fx_{fx_id}",
        SINGLE.format(kind=kind, desc=desc, style=STYLE_16))

# --- C group: enemy status marks ------------------------------------------

MARKS = [
    ("mark_frozen",
     "a shell of pale ice-blue crystal facets wrapping around a hollow centre, "
     "sharp white frost spikes on the rim, a few white frost specks. The "
     "centre is EMPTY and shows the background through it - a covering shell, "
     "not a solid ball."),
    ("mark_burning",
     "a wreath of orange-red and yellow flame tongues wrapping around a hollow "
     "centre, ember sparks, hot white-yellow inner tips. The centre is EMPTY "
     "and shows the background through it - a wreath, not a solid ball."),
    ("mark_slowed",
     "a pale cyan-blue frost rune aura: three curved icy wind arcs circling a "
     "hollow centre, small ice crystals, thin white-blue mist. The centre is "
     "EMPTY and shows the background through it."),
]

for mark_id, desc in MARKS:
    job(mark_id,
        SINGLE.format(kind="status overlay", desc=desc, style=STYLE_16))

# --- D group: boss -------------------------------------------------------

BOSS_ROAR = (
    "Use the image just shown as the visual reference: the same towering "
    "stone-pillar boss creature seen from a high three-quarter top-down angle. "
    "Keep its exact silhouette, palette, proportions and pixel scale.\n\n"
    "Pixel-art animation sheet: a 2-column by 2-row grid of FOUR frames of that "
    "boss on a solid pure magenta (#FF00FF) background, one frame per cell, wide "
    "flat magenta margins, nothing crossing a cell edge.\n\n"
    "Frame 1 (top-left) roar wind-up: the boss leans back, both heavy stone "
    "arms lifted and drawn in, chin raised, faint dust rising at the base.\n"
    "Frame 2 (top-right) roar peak: the boss throws its head forward, arms "
    "flung wide and up, mouth wide open, a cyan-white shockwave arc bursting "
    "from the mouth.\n"
    "Frame 3 (bottom-left) roar hold: arms still wide, the body glowing hot "
    "along its cracks, a dust ring pushed outward.\n"
    "Frame 4 (bottom-right) roar recover: arms lowering, head coming back down, "
    "dust settling.\n\n"
    "Style: 16-bit pixel art, chunky square pixels, hard edges, limited palette "
    "(weathered sandstone, dusk teal-blue shadow, dark navy outlines), crisp "
    "dark navy outlines, no anti-aliasing, no gradients.\n\n"
    "Strict: exactly four frames of the SAME boss in a 2x2 grid, nothing else in "
    "frame. Flat magenta background. No text, labels, panels or grid lines."
)

BOSS_SHATTER = (
    "Use the image just shown as the visual reference: the same towering "
    "stone-pillar boss creature seen from a high three-quarter top-down angle. "
    "Keep its exact silhouette, palette, proportions and pixel scale.\n\n"
    "Pixel-art animation sheet: a 2-column by 2-row grid of FOUR frames of that "
    "boss on a solid pure magenta (#FF00FF) background, one frame per cell, wide "
    "flat magenta margins, nothing crossing a cell edge.\n\n"
    "Frame 1 (top-left) cracks spread: deep cyan-blue cracks ignite across the "
    "stone shell, hairline fractures branching over the body, arms lifting.\n"
    "Frame 2 (top-right) shell burst: the outer sand shell breaks apart, chunks "
    "of stone and sand flying outward, bright cyan-blue light bursting from the "
    "seams.\n"
    "Frame 3 (bottom-left) crumble: the shell is mostly gone, the cracked core "
    "stands exposed and glows cyan-blue, dust cloud around the base.\n"
    "Frame 4 (bottom-right) settle: the abyss form stands still, shell gone, "
    "cyan-blue fissures glowing across the dark stone, dust drifting.\n\n"
    "Style: 16-bit pixel art, chunky square pixels, hard edges, limited palette "
    "(weathered sandstone, dark stone, cyan-blue glow, dusk teal-blue shadow, "
    "dark navy outlines), crisp dark navy outlines, no anti-aliasing, no "
    "gradients.\n\n"
    "Strict: exactly four frames of the SAME boss in a 2x2 grid, nothing else in "
    "frame. Flat magenta background. No text, labels, panels or grid lines."
)

BOSS_BERSERK = (
    "Use the image just shown as the visual reference: the same towering "
    "stone-pillar boss creature seen from a high three-quarter top-down angle. "
    "Keep its exact silhouette, proportions and pixel scale.\n\n"
    "Pixel-art game asset: ONE single berserk-rage version of that boss ALONE at "
    "the centre of a solid pure magenta (#FF00FF) background.\n\n"
    "Subject: the boss drenched in berserk rage. Its whole body glows hot "
    "crimson-red, brightest hot yellow-white at the chest core and the arm "
    "joints, deep crimson at the outer edges, a red aura halo hugging the "
    "outline, red embers and heat haze rising off the shoulders. The body "
    "shape stays identical to the reference - only the colouring changes to "
    "red rage.\n\n"
    "The subject fills about 70 percent of the frame, centred, wide flat magenta "
    "margins. Nothing else in frame: no panel, no words, no watermark.\n\n"
    "Style: 16-bit pixel art, chunky square pixels, hard edges, limited palette "
    "(crimson, hot orange, yellow-white, dark navy outlines), crisp dark navy "
    "outlines, no anti-aliasing, no gradients.\n\n"
    "Strict: exactly one boss, centred on flat pure magenta. No text, labels, "
    "panels or grid lines."
)

VIGNETTE = (
    "Pixel-art game SCREEN EFFECT overlay: a full-frame crimson red vignette "
    "that hugs the outer border of the image and fades to nothing in the middle.\n\n"
    "The outer 18 percent of all four edges is a glowing red band - deep crimson "
    "at the very border, hot red just inside it - with a hard-edged, "
    "pixel-dithered inward falloff and a few faint ember-red wisps licking "
    "inward. The central region is COMPLETELY EMPTY flat magenta so it can be "
    "chroma-keyed away, leaving only the red edge glow.\n\n"
    "Style: 16-bit pixel art, chunky square pixels, hard dithered edges, limited "
    "palette (deep crimson, hot red, orange-red), no anti-aliasing.\n\n"
    "Strict: only the border ring and its falloff, nothing else. Flat magenta "
    "everywhere else. No text, labels, panels, characters or grid lines."
)

job("boss_roar", BOSS_ROAR, size="1536x1024", ref=BOSS_REF)
job("boss_shatter", BOSS_SHATTER, size="1536x1024", ref=BOSS_REF)
job("boss_berserk_overlay", BOSS_BERSERK, size="1024x1024", ref=BOSS_REF)
job("screen_berserk_vignette", VIGNETTE, size="1024x1024")

# ------------------------------------------------------------------- runner


def run(j):
    prompt_path = os.path.join(PROMPTS, f"{j['id']}.md")
    with open(prompt_path, "w") as fh:
        fh.write(j["prompt"])
    out = os.path.join(RAW, f"{j['id']}.png")
    cmd = ["vibegame", "art", "gen", "image", "-t", prompt_path, "-o", out,
           "--size", j["size"], "--quality", j["quality"]]
    if j["ref"]:
        cmd += ["-i", j["ref"]]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    ok = r.returncode == 0 and os.path.exists(out)
    return j["id"], ok, (r.stdout + r.stderr).strip().splitlines()[-1:] and \
        (r.stdout + r.stderr).strip().splitlines()[-1] or ""


if __name__ == "__main__":
    only = sys.argv[1:] or None
    todo = [j for j in JOBS if not only or j["id"] in only]
    print(f"{len(todo)} jobs")
    with ThreadPoolExecutor(max_workers=3) as pool:
        for jid, ok, msg in pool.map(run, todo):
            print(("OK   " if ok else "FAIL ") + jid + " :: " + msg, flush=True)
