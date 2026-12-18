"""PRD 6.1-6.3 + Edge 16: the three card upgrade under a thumb.

The three cards are on screen at the same time, every card is a whole touch
target (the blank area of a card selects it), every card is at least 44px
tall, the card face tells what the upgrade changes, and the same holds in the
degraded portrait mode.

Runtime state used (plan.md 3):
  upgrade.visible / upgrade.options   (already there)
  build.skills / build.passives        (already there)
DOM read: .up-card (rect, label, desc), document.elementFromPoint.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from vgrt import check, close_to, fail  # noqa: E402
from mobilekit import Suite  # noqa: E402

EVIDENCE = sys.argv[1] if len(sys.argv) > 1 else "."
suite = Suite(EVIDENCE)
rt = suite.rt

# The behaviour words the lead accepted for the weak card face check (R9).
KEYWORDS = ("覆盖", "改为", "额外", "概率", "无视", "减少", "提升",
            "每秒", "半径", "持续", "变为", "追加", "缩短", "延长")
# A card face that is only a number is not a behaviour description.
DEGENERATE = re.compile(r"^[+\-−]?\s*\d+(\.\d+)?\s*%")

CARDS_JS = """
const cards = Array.from(document.querySelectorAll('.up-card'));
const container = document.getElementById('game-container');
const box = container ? container.getBoundingClientRect() : null;
const overlap = (a, b) =>
  !(a.right <= b.x || b.right <= a.x || a.bottom <= b.y || b.bottom <= a.y);
const list = cards.map(c => {
  const r = c.getBoundingClientRect();
  return {
    label: (c.querySelector('.up-card-label') || {}).textContent || '',
    desc: (c.querySelector('.up-card-desc') || {}).textContent || '',
    x: r.x, y: r.y, w: r.width, h: r.height,
    left: r.left, top: r.top, right: r.right, bottom: r.bottom,
  };
});
const pairs = [];
for (let i = 0; i < list.length; i++) {
  for (let j = i + 1; j < list.length; j++) {
    if (overlap(list[i], list[j])) pairs.push([i, j]);
  }
}
return {cards: list, container: box ? {x: box.x, y: box.y, w: box.width, h: box.height,
                                      left: box.left, top: box.top,
                                      right: box.right, bottom: box.bottom} : null,
        overlapping: pairs};
"""


def show_real_cards():
    """Roll the real card set and put it on screen."""
    return suite.eval_dom("""
const progression = sceneTree.nodes.get('progression');
const options = progression.rollOptions();
if (!options || options.length === 0) return {options: []};
const build = sceneTree.nodes.get('build_state');
const buildState = build.runtimeState();
const baseline = options.map(o => ({
  key: o.key, kind: o.kind, id: o.id, level: o.level, currentLevel: o.currentLevel,
  label: o.label, desc: o.desc,
  before: (o.kind === 'skill' ? buildState.skills[o.id] : buildState.passives[o.id]),
}));
const shown = sceneTree.nodes.get('upgrade_choice').debugShowOptions(options);
return {options: baseline, shown};
""")


def click_blank_area(label):
    """Click a point of the card that carries no icon and no text."""
    return suite.eval_dom("""
const cards = Array.from(document.querySelectorAll('.up-card'));
const card = cards.find(c => ((c.querySelector('.up-card-label') || {}).textContent || '') === %s);
if (!card) return {found: false};
const r = card.getBoundingClientRect();
let hit = null;
for (let y = r.top + 2; y < r.bottom - 1 && !hit; y += 2) {
  for (let x = r.left + 2; x < r.right - 1; x += 2) {
    const el = document.elementFromPoint(x, y);
    if (el === card) { hit = {x, y}; break; }
  }
}
if (!hit) return {found: true, blank: false};
const clock = window.__vibegameClock;
clock.dispatching = true;
card.click();
clock.dispatching = false;
return {found: true, blank: true, point: hit};
""" % ("'" + label.replace("'", "\\'") + "'"))


print("== the three cards are on screen at the same time (6.3) ==")
suite.reset()
suite.start_combat()
rolled = suite.dump("upgrade_roll.json", show_real_cards())
check(rolled.get("shown") is True, "the card set is on screen (%s)" % rolled.get("shown"))
check(len(rolled.get("options", [])) == 3,
      "three cards were rolled (%s)" % len(rolled.get("options", [])))
rt.continue_frames(2)
shown_state = suite.state()
check(shown_state["upgrade"]["visible"] is True,
      "the run reports the open overlay (%s)" % shown_state["upgrade"]["visible"])
rolled_keys = [option["key"] for option in rolled["options"]]
check(list(shown_state["upgrade"]["options"]) == rolled_keys,
      "the run reports the offered cards (%s)" % shown_state["upgrade"]["options"])

layout = suite.dump("upgrade_cards.json", suite.eval_dom(CARDS_JS))
cards = layout["cards"]
check(len(cards) == 3, "three cards are rendered (%s)" % len(cards))
check(not layout["overlapping"], "the cards do not cover each other (%s)" % layout["overlapping"])
container = layout["container"]
check(container is not None, "the game container is measured")
outside = [c["label"] for c in cards
           if container and (c["left"] < container["left"] or c["right"] > container["right"]
                             or c["top"] < container["top"] or c["bottom"] > container["bottom"])]
check(not outside, "every card is inside the game frame (%s)" % outside)

suite.screenshot("upgrade_cards.png")

print("== every card is a thumb sized touch target (6.2) ==")
small = [c for c in cards if c["h"] < 44]
check(not small, "every card is at least 44px tall (%s)" % small)

print("== the card face tells what the upgrade changes (6.2) ==")
hits = {}
for option in rolled["options"]:
    desc = option["desc"] or ""
    found = [word for word in KEYWORDS if word in desc]
    hits[option["key"]] = found
    check(len(desc) >= 12,
          "the card face of %s is a sentence (%d characters)" % (option["key"], len(desc)))
    check(any(character.isdigit() for character in desc),
          "the card face of %s carries a concrete number" % option["key"])
    check(not DEGENERATE.match(desc.strip()),
          "the card face of %s is not a bare percentage" % option["key"])
    if not found:
        print("  note  the card face of %s does not use a behaviour word (%s)"
              % (option["key"], desc))
suite.dump("upgrade_card_words.json", hits)

print("== the blank area of a card selects it (6.2) ==")
target = rolled["options"][0]
store = "skills" if target["kind"] == "skill" else "passives"
before = rt.state()["build"][store][target["id"]]
click = suite.dump("upgrade_click.json", click_blank_area(target["label"]))
check(click.get("found") is True, "the card of %s is on screen" % target["key"])
check(click.get("blank") is True,
      "the card has a blank area that belongs to the card itself (%s)" % click)
rt.continue_frames(2)
after_state = suite.state()
check(after_state["upgrade"]["visible"] is False,
      "the overlay closed after the click (%s)" % after_state["upgrade"]["visible"])
after = after_state["build"][store][target["id"]]
check(after == before + 1,
      "the picked upgrade went into the build (%s -> %s)" % (before, after))

print("== the cards stay usable in the degraded portrait mode (Edge 16) ==")
# The phone is upright (the orientation hook replaces the answer of
# `_isPortrait()`; the headless browser cannot be rotated).
rt.eval("window.__vibegameForceOrientation('portrait'); return 'ok';")
rt.eval("sceneTree.nodes.get('game_manager').enterPortraitDegraded(); return 'ok';")
rt.continue_frames(6)
degraded = suite.state()
check(degraded["orientationMode"] == "portraitDegraded",
      "the run is in the degraded mode (%s)" % degraded["orientationMode"])
rolled_portrait = suite.dump("upgrade_roll_portrait.json", show_real_cards())
check(rolled_portrait.get("shown") is True, "the cards are on screen in the degraded mode")
rt.continue_frames(2)
portrait_layout = suite.dump("upgrade_cards_portrait.json", suite.eval_dom(CARDS_JS))
portrait_cards = portrait_layout["cards"]
check(len(portrait_cards) == 3,
      "three cards are rendered in the degraded mode (%s)" % len(portrait_cards))
small_portrait = [c for c in portrait_cards if c["h"] < 44]
check(not small_portrait, "every card is at least 44px tall in the degraded mode (%s)" % small_portrait)
portrait_target = rolled_portrait["options"][0]
portrait_store = "skills" if portrait_target["kind"] == "skill" else "passives"
portrait_before = rt.state()["build"][portrait_store][portrait_target["id"]]
portrait_click = suite.dump("upgrade_click_portrait.json", click_blank_area(portrait_target["label"]))
check(portrait_click.get("blank") is True,
      "the card has a blank area in the degraded mode (%s)" % portrait_click)
rt.continue_frames(2)
portrait_after = rt.state()
check(portrait_after["upgrade"]["visible"] is False,
      "the overlay closed in the degraded mode (%s)" % portrait_after["upgrade"]["visible"])
check(portrait_after["build"][portrait_store][portrait_target["id"]] == portrait_before + 1,
      "the upgrade went into the build in the degraded mode (%s -> %s)"
      % (portrait_before, portrait_after["build"][portrait_store][portrait_target["id"]]))

errors = rt.console_errors()
check(not errors, "the console has no errors (%s)" % errors)
print("UPGRADE_TOUCH_OK")
