"""The real art is what the runtime actually draws.

Every monster has to use its own sheet (not the old placeholder), the boss has
to swap its frame when the phase changes, and the colliders must not have
followed the art: the monsters are 44x44 pixels but their hitbox is still the
12 pixel circle from the entity template (PRD 2.3 rule 3 / Edge 2).
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from vgrt import Runtime, check  # noqa: E402

EVIDENCE = sys.argv[1] if len(sys.argv) > 1 else "."
rt = Runtime(os.environ["PORT"])

MONSTERS = {
    "charger": "enemy_charger",
    "circler": "enemy_circler",
    "slinger": "enemy_slinger",
    "bladder": "enemy_bladder",
    "splitter": "enemy_splitter",
    "sneak": "enemy_sneak",
    "summoner": "enemy_summoner",
    "shieldbearer": "enemy_shieldbearer",
}


def dump(name, value):
    with open(os.path.join(EVIDENCE, name), "w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, ensure_ascii=False)
    return value


rt.reset()
rt.eval('sceneTree.nodes.get("overlay")._handleAction("title","startRun"); return "ok";')
rt.continue_frames(4)
check(rt.state()["sceneState"] == "combat", "the run is in combat")

print("== the player uses the animated sheet ==")
player = dump("player_visual.json", rt.eval("""
const p = sceneTree.nodes.get('player');
const v = p.visualObject;
return {
  texture: v.texture ? v.texture.key : null,
  frame: v.frame ? v.frame.name : null,
  width: v.displayWidth, height: v.displayHeight,
  origin: {x: v.originX, y: v.originY},
  animClips: Object.keys(p._animationsDef.clips || {}),
};
"""))
check(player["texture"] == "player", f"the player draws the player sheet ({player['texture']})")
check(player["width"] == 30 and player["height"] == 43, f"the player is 30x43 ({player['width']}x{player['height']})")
check(player["origin"] == {"x": 0.5, "y": 0.5}, f"the player pivot is centered ({player['origin']})")
check(len(player["animClips"]) >= 3, f"the player has animation clips ({player['animClips']})")

print("== every monster draws its own sheet ==")
# Spawn one of each monster on the field and read the texture back.
rt.eval("""
const d = sceneTree.nodes.get('wave_director');
d.debugClearField();
return 'ok';
""")
rt.continue_frames(2)
spawned = []
for kind in MONSTERS:
    rt.eval(f'sceneTree.nodes.get("wave_director").debugSpawn("{kind}", {900 + len(spawned) * 30}, 700); return "ok";')
    spawned.append(kind)
rt.continue_frames(20)

visuals = dump("monster_visuals.json", rt.eval("""
const d = sceneTree.nodes.get('wave_director');
return d.enemies.map(e => {
  const v = e.visualObject;
  return {
    type: e.type,
    texture: v && v.texture ? v.texture.key : null,
    width: v ? v.displayWidth : null,
    height: v ? v.displayHeight : null,
    origin: v ? {x: v.originX, y: v.originY} : null,
    colliderRadius: e.colliderRadius,
    contactRadius: e.contactRadius,
    alpha: v ? v.alpha : null,
  };
});
"""))
by_type = {v["type"]: v for v in visuals}
check(len(by_type) == len(MONSTERS), f"all eight monsters are on the field ({len(by_type)})")
for kind, texture in MONSTERS.items():
    entry = by_type.get(kind)
    if not entry:
        check(False, f"the {kind} is on the field")
        continue
    check(entry["texture"] == texture, f"the {kind} draws [{texture}] ({entry['texture']})")
    check(entry["width"] == 44 and entry["height"] == 44,
          f"the {kind} is 44x44 ({entry['width']}x{entry['height']})")
    check(entry["origin"] == {"x": 0.5, "y": 0.5}, f"the {kind} pivot is centered ({entry['origin']})")
    check(entry["colliderRadius"] == 12 and entry["contactRadius"] == 12,
          f"the {kind} kept the 12px collider ({entry['colliderRadius']}/{entry['contactRadius']})")

print("== the stealth monster is translucent, the others are not ==")
sneak = by_type.get("sneak")
check(sneak is not None and sneak["alpha"] < 0.9, f"the sneak is faded out ({sneak['alpha'] if sneak else None})")
others = [v for k, v in by_type.items() if k != "sneak"]
check(all(v["alpha"] == 1 for v in others), "every other monster is fully opaque")

print("== the boss swaps its frame with the phase ==")
rt.eval('sceneTree.nodes.get("wave_director").debugSetPhase("boss"); return "ok";')
rt.continue_frames(30)
phases = {}
for phase in (1, 2, 3):
    state = dump(f"boss_phase_{phase}.json", rt.eval(
        'sceneTree.nodes.get("wave_director").debugForceBossPhase(%d); return "ok";' % phase))
    rt.continue_frames(4)
    frame = rt.eval("""
    const b = sceneTree.nodes.get('wave_director').bossNode;
    const v = b ? b.visualObject : null;
    return {
      frame: v && v.frame ? v.frame.name : null,
      tint: v ? v.tintTopLeft : null,
      width: v ? v.displayWidth : null,
      height: v ? v.displayHeight : null,
      origin: v ? {x: v.originX, y: v.originY} : null,
      contactRadius: b ? b.contactRadius : null,
      phase: b ? b.phase : null,
    };
    """)
    phases[phase] = frame
    check(frame["frame"] == f"phase_{phase}", f"the boss shows phase_{phase} ({frame['frame']})")
    check(frame["width"] == 64 and frame["height"] == 64, f"the boss is 64x64 ({frame['width']}x{frame['height']})")
    check(frame["origin"] == {"x": 0.5, "y": 0.5}, f"the boss pivot is centered ({frame['origin']})")
    check(frame["contactRadius"] == 32, f"the boss kept the 32px collider ({frame['contactRadius']})")

print("== the boss rage tints the boss, it does not change the fight ==")


def is_rage_tint(tint):
    """The berserk glow: the red channel stays, green and blue drop."""
    if tint is None:
        return False
    red = (tint >> 16) & 0xFF
    green = (tint >> 8) & 0xFF
    blue = tint & 0xFF
    return red == 255 and green < 255 and blue < 255


# The berserk phase track (GDD v1.3, task 009) guarantees a layer per phase
# line: phase 2 gives at least one layer, phase 3 at least two. The boss is
# therefore white in phase 1 and red from the phase 2 line on. The tint of
# every phase was captured in the loop above.
check(phases[1]["tint"] == 16777215,
      f"the boss is untinted outside of a rage ({phases[1]['tint']})")
check(is_rage_tint(phases[2]["tint"]),
      f"the phase line tints the boss red ({phases[2]['tint']})")
check(is_rage_tint(phases[3]["tint"]),
      f"the boss keeps the red glow in phase 3 ({phases[3]['tint']})")

print("== the arena uses the painted tile set ==")
arena = dump("arena_visual.json", rt.eval("""
const a = sceneTree.nodes.get('arena');
const layers = a._phaserLayers || {};
const scene = a.scene;
const tex = scene && scene.textures ? scene.textures.get('arena_semantic') : null;
const src = tex && tex.source && tex.source[0] ? tex.source[0] : null;
return {
  tileSize: a._tileSize,
  mapWidth: a._mapWidth, mapHeight: a._mapHeight,
  tilesetTexture: scene && scene.textures ? (scene.textures.exists('arena_semantic') ? 'arena_semantic' : null) : null,
  tilesetWidth: src ? src.width : null,
  tilesetHeight: src ? src.height : null,
  layerCount: Object.keys(layers).length,
  layerDepths: Object.keys(layers).map(k => layers[k] ? layers[k].depth : null),
};
"""))
check(arena["tileSize"] == 40, f"the tile size is 40px ({arena['tileSize']})")
check(arena["tilesetTexture"] == "arena_semantic", f"the arena draws the painted tiles ({arena['tilesetTexture']})")
check(arena["tilesetWidth"] == 200 and arena["tilesetHeight"] == 160,
      f"the tile sheet is 200x160 ({arena['tilesetWidth']}x{arena['tilesetHeight']})")
check(arena["layerCount"] >= 3, f"the arena has ground, face and top layers ({arena['layerCount']})")
check(min(arena["layerDepths"]) == 0, f"the ground layer is the lowest tile layer ({arena['layerDepths']})")

print("== the ground is the seamless desert sheet ==")
ground = dump("ground_visual.json", rt.eval("""
const b = sceneTree.nodes.get('arena_builder')._groundBackdrop;
if (!b) return null;
const scene = b.scene;
const manager = scene ? scene.textures : null;
// A TileSprite keeps its own canvas texture (the key is a uuid), so the
// source sheet is looked up in the texture manager by its loader key.
let key = null;
let source = null;
if (manager) {
  for (const candidate of ['ground_desert_mosaic', 'ground_desert']) {
    if (!manager.exists(candidate)) continue;
    key = candidate;
    const tex = manager.get(candidate);
    const src = tex && tex.source ? tex.source[0] : null;
    source = src ? {width: src.width, height: src.height} : null;
    break;
  }
}
return {
  texture: key,
  width: b.width, height: b.height,
  origin: {x: b.originX, y: b.originY},
  depth: b.depth,
  sourceWidth: source ? source.width : null,
  sourceHeight: source ? source.height : null,
};
"""))
check(ground is not None, "the arena has a ground backdrop")
if ground:
    check(ground["texture"] in ("ground_desert_mosaic", "ground_desert"),
          f"the ground is the seamless desert sheet ({ground['texture']})")
    check(ground["width"] == 2400 and ground["height"] == 1800,
          f"the ground covers the whole arena ({ground['width']}x{ground['height']})")
    check(ground["origin"] == {"x": 0, "y": 0}, f"the ground starts at the arena origin ({ground['origin']})")
    check(ground["depth"] < 0, f"the ground sits under the tile layers ({ground['depth']})")
    check(ground["sourceWidth"] == 784 and ground["sourceHeight"] == 520,
          f"the ground sheet is the 2x2 mosaic ({ground['sourceWidth']}x{ground['sourceHeight']})")

errors = rt.console_errors()
check(not errors, f"the console has no errors ({errors})")
print("ART_RUNTIME_OK")
