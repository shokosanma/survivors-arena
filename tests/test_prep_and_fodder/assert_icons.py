"""Task 009 section 8: the pixel icons on the cards and on the starter panel.

Covers plan.md section 6.2, rows 37-39:

  * the three-choice card face shows the pixel icon of the asset and not the
    inline SVG (prd.md 8.3),
  * a missing icon falls back to the inline SVG, without an empty icon and
    without a broken image (prd.md 8.3, Edge 15),
  * the starter skill panel shows the icons as well (prd.md 8.2).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EVIDENCE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "evidence")
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
from vgrt import check  # noqa: E402
from prepkit import NEUTRAL_STARTER, Suite, js  # noqa: E402

suite = Suite(EVIDENCE)

# The fallback SVG of the module (the shape a card keeps when the asset is
# missing).
FALLBACK_SVG = '<svg viewBox="0 0 16 16" shape-rendering="crispEdges" fill="currentColor"><rect width="16" height="16"/></svg>'


def broken_images(card):
    return [img for img in card["iconImgs"] if img["complete"] and img["naturalWidth"] == 0]


print("== the card face shows the pixel icon ==")
suite.reset()
suite.start_combat(starter=NEUTRAL_STARTER)
suite.open_upgrade()
# The images are browser resources: a few frames give the page the time to
# load them.
suite.rt.continue_frames(3)
cards = suite.cards()
check(len(cards) == 3, f"the three cards are on the screen ({len(cards)})")
details = suite.field("progression", "optionDetails")
check(len(details) == 3, f"the three candidates are known ({len(details)})")
for detail in details:
    check(str(detail.get("iconKey", "")).startswith("ui_icon_"),
          f"the candidate carries its icon key ({detail})")
for card in cards:
    check(len(card["iconImgs"]) >= 1,
          f"the card shows an image instead of the inline SVG ({card['iconHtml'][:120]})")
    for img in card["iconImgs"]:
        check("icon_" in (img["src"] or ""), f"the image is the pixel icon ({img['src']})")
        check(img["naturalWidth"] > 0, f"the pixel icon loaded ({img})")
suite.dump("icons_cards.json", {"cards": cards, "details": details})

print("== a missing icon falls back to the inline SVG ==")
hook = suite.rt.eval(
    "const u = sceneTree.nodes.get('upgrade_choice');"
    "return typeof u.debugShowOptions;"
)
check(hook == "function",
      f"the upgrade choice offers the debug hook of plan.md 6.3 ({hook})")
suite.rt.eval(
    "const u = sceneTree.nodes.get('upgrade_choice');"
    "u.debugShowOptions([{"
    "  key: 'skill:returning_blades', kind: 'skill', id: 'returning_blades',"
    "  label: '回旋刃 Lv1→Lv2', desc: '图标回退用例', category: 'offense',"
    "  level: 2, isNew: false, iconKey: 'ui_icon___not_registered__',"
    "  icon: '%s'}]);"
    "return 'ok';" % FALLBACK_SVG
)
suite.rt.continue_frames(3)
cards = suite.cards()
check(len(cards) == 1, f"the debug card is on the screen ({len(cards)})")
if cards:
    card = cards[0]
    check(card["iconHtml"].strip() != "", "the card icon is not empty")
    check(not broken_images(card), f"no broken image is left behind ({card['iconImgs']})")
    has_svg = "<svg" in card["iconHtml"].lower()
    has_loaded_image = any(img["naturalWidth"] > 0 for img in card["iconImgs"])
    check(has_svg or has_loaded_image,
          f"the missing icon fell back to the inline SVG ({card['iconHtml'][:120]})")
suite.dump("icons_fallback.json", cards)

print("== the starter skill panel shows the icons ==")
suite.reset()
entry = suite.rt.eval(
    "const el = document.querySelector('#vg-menu-title-outer');"
    "if (!el) return null;"
    "const b = [...el.querySelectorAll('button')].find(x => x.textContent.includes('初始技能'));"
    "return b ? b.dataset.action : null;"
)
check(entry is not None, "the title screen offers the starter skill")
if entry:
    suite.rt.eval(
        "sceneTree.nodes.get('overlay')._handleAction('title', %s); return 'ok';" % js(entry)
    )
    suite.rt.continue_frames(3)
    panel = suite.rt.eval(
        "const el = document.querySelector('#vg-menu-title-outer');"
        "if (!el) return [];"
        "return [...el.querySelectorAll('img')]"
        "  .filter(i => (i.getAttribute('src') || '').includes('icon_'))"
        "  .map(i => ({src: i.getAttribute('src'), complete: !!i.complete, naturalWidth: i.naturalWidth}));"
    )
    check(len(panel) >= 6, f"the panel shows the six skill icons ({len(panel)})")
    for img in panel:
        check(img["naturalWidth"] > 0, f"the panel icon loaded ({img})")
    suite.dump("icons_starter_panel.json", panel)

errors = suite.rt.console_errors()
check(not errors, f"the console has no errors ({errors})")
print("ICONS_OK")
