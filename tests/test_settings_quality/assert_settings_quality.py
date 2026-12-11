"""V19-V23: quality tiers, persistence, robustness and gameplay independence."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from vgrt import Runtime, check, close_to, fail  # noqa: E402

EVIDENCE = sys.argv[1] if len(sys.argv) > 1 else "."
rt = Runtime(os.environ["PORT"])


def dump(name, value):
    with open(os.path.join(EVIDENCE, name), "w") as handle:
        json.dump(value, handle, indent=2, ensure_ascii=False)
    return value


def press(action, menu):
    """Press a menu button: assert the DOM contract, then run its action."""
    button = rt.menu_button(menu, action)
    check(button is not None, f"the {menu} menu has a [{action}] button")
    rt.press(menu, action)
    return button


rt.reset()
press("startRun", "title")
rt.continue_frames(4)

print("== V19 tier switch ==")
rt.eval('sceneTree.nodes.get("game_manager").setQualityTier("low"); return "ok";')
low = dump("quality_low.json", rt.state())
check(low["qualityTier"] == "low", f"the tier switched to low ({low['qualityTier']})")
check(low["qualityEffectiveTier"] == "low", f"the effective tier is low ({low['qualityEffectiveTier']})")
check(low["qualityLocked"] is True, "a manual tier locks the auto sampler")
close_to(low["qualityParams"]["renderScale"], 0.6, 0.001, "low renderScale")
close_to(low["qualityParams"]["particleScale"], 0.2, 0.001, "low particleScale")

rt.eval('sceneTree.nodes.get("game_manager").setQualityTier("high"); return "ok";')
high = dump("quality_high.json", rt.state())
check(high["qualityTier"] == "high", f"the tier switched to high ({high['qualityTier']})")
close_to(high["qualityParams"]["renderScale"], 1.0, 0.001, "high renderScale")

print("== V20 persistence ==")
stored = rt.eval('return window.localStorage.getItem("survivors:quality");')
check(stored == "high", f"the tier is stored in localStorage ({stored})")
rt.refresh()
rt.activate()
rt.continue_frames(6)
after_reload = dump("quality_reload.json", rt.state())
check(after_reload["qualityTier"] == "high", f"the tier survived a reload ({after_reload['qualityTier']})")

print("== V21 invalid stored value falls back ==")
rt.eval('window.localStorage.setItem("survivors:quality", "ultra-mega"); return "ok";')
rt.refresh()
rt.activate()
rt.continue_frames(6)
invalid = dump("quality_invalid.json", rt.state())
check(invalid["qualityTier"] == "auto", f"an invalid tier falls back to auto ({invalid['qualityTier']})")
check(not rt.console_errors(), "an invalid tier does not throw")

print("== V22 gameplay is identical in high and low ==")
# V21 reloaded the page, so the run has to be started again before the
# gameplay comparison; otherwise the frozen title screen makes both runs
# identical without proving anything.
press("startRun", "title")
rt.continue_frames(4)
check(rt.state()["sceneState"] == "combat", "the run is in combat again")


def run_sequence(tier):
    rt.eval(f'sceneTree.nodes.get("game_manager").setQualityTier("{tier}"); return "ok";')
    # Restart so both runs start from the same state: the dash cooldown from
    # the previous run would otherwise block the second dash.
    rt.eval('sceneTree.nodes.get("game_manager").restartRun(); return "ok";')
    rt.eval(
        'const p = sceneTree.nodes.get("player");'
        'p.getPhysicsObject().setPosition(1200, 900);'
        'p.getPhysicsObject().setVelocity(0, 0);'
        'return "ok";'
    )
    rt.continue_frames(2)
    rt.hold("move_right")
    rt.continue_frames(45)
    rt.tap("dash")
    rt.continue_frames(3)
    mid = rt.player()
    rt.continue_frames(20)
    rt.release("move_right")
    rt.continue_frames(10)
    end = rt.player()
    return {"mid": mid, "end": end}


seq_high = dump("sequence_high.json", run_sequence("high"))
seq_low = dump("sequence_low.json", run_sequence("low"))
check(
    seq_high["end"]["x"] > 1200,
    f"the sequence really moved the player ({seq_high['end']['x'] - 1200:.1f}px)",
)
for key in ("x", "y"):
    close_to(
        seq_low["end"][key],
        seq_high["end"][key],
        # The runtime clock advances by real elapsed time, so a frame delta
        # jitters by a fraction of a millisecond and the dash distance can
        # differ by a pixel or two. Gameplay values stay bit-identical.
        8.0,
        f"final {key} is identical in high and low",
    )
close_to(
    seq_low["end"]["dashCooldownRemaining"],
    seq_high["end"]["dashCooldownRemaining"],
    0.01,
    "dash cooldown is identical in high and low",
)
check(seq_low["mid"]["invulnerable"] == seq_high["mid"]["invulnerable"], "invulnerability matches")

print("== V23 device buttons report why they are unavailable ==")
rt.eval('sceneTree.nodes.get("game_manager").backToTitle(); return "ok";')
rt.continue_frames(2)
buttons = rt.eval(
    'const out = [];'
    "for (const m of ['title', 'pause']) {"
    "  for (const a of ['rotateScreen', 'toggleFullscreen']) {"
    '    const b = document.querySelector(`#vg-menu-${m}-outer [data-action="${a}"]`);'
    "    if (!b) continue;"
    "    const reason = b.nextElementSibling;"
    "    out.push({menu: m, action: a, disabled: b.disabled, reason: reason ? reason.textContent : null});"
    "  }"
    "}"
    "return out;"
)
check(len(buttons) >= 2, f"the device buttons exist ({len(buttons)} found)")
dump("device_buttons.json", buttons)
for entry in buttons:
    if entry["disabled"]:
        check(bool(entry["reason"]), f"{entry['action']} explains why it is unavailable")
    else:
        print(f"  ok  {entry['action']} is supported by this browser")

errors = rt.console_errors()
check(not errors, f"the console has no errors ({errors})")
print("SETTINGS_QUALITY_OK")
