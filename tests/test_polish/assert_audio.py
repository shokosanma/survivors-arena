"""The audio layer (task 007, PRD 2.4).

The game used to be completely silent while the GDD asks for a sound on
every hit, every skill and every boss berserk. The layer is checked here:

  - the audio node exists and reports its state;
  - the pause menu carries a mute button and the button really flips the
    layer (and the label follows);
  - the choice survives a reload;
  - the events of the game reach the layer (a skill cast is counted);
  - a frame cannot stack an unbounded number of sounds;
  - nothing writes an error into the console.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EVIDENCE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "evidence")
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
from vgrt import Runtime, check  # noqa: E402

rt = Runtime(os.environ["PORT"])


def dump(name, value):
    os.makedirs(EVIDENCE, exist_ok=True)
    import json
    path = os.path.join(EVIDENCE, name)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, ensure_ascii=False)
    return value


rt.reset()

print("== the audio layer is alive ==")
state = rt.state()
audio = state.get("audio")
check(audio is not None, f"the runtime reports the audio layer ({state.get('audio')})")
check(audio["ready"] is True, f"the layer is ready ({audio})")
check(audio["muted"] is False, f"the game starts with the sound on ({audio})")
check(audio["maxVoices"] >= 4, f"the voice cap is sane ({audio})")
check(audio["soundsPerFrame"] >= 1, f"the frame budget is sane ({audio})")

print("== the pause menu carries the mute button ==")
button = rt.menu_button("pause", "toggleMute")
check(button is not None, f"the pause menu has a [toggleMute] button ({button})")
check("音效" in (button or {}).get("label", ""),
      f"the button says what it does ({button})")

print("== the button really mutes the game ==")
rt.press("pause", "toggleMute")
after = rt.state()["audio"]
check(after["muted"] is True, f"the layer is muted now ({after})")
label = rt.menu_button("pause", "toggleMute")
check("关" in (label or {}).get("label", ""),
      f"the button shows the new state ({label})")
rt.press("pause", "toggleMute")
back = rt.state()["audio"]
check(back["muted"] is False, f"the sound comes back ({back})")

print("== the choice survives a reload ==")
rt.press("pause", "toggleMute")
check(rt.state()["audio"]["muted"] is True, "the layer is muted before the reload")
rt.refresh()
rt.activate()
reloaded = rt.state()["audio"]
check(reloaded["muted"] is True, f"the mute survives the reload ({reloaded})")
rt.eval("sceneTree.nodes.get('audio_manager').setMuted(false); return 'ok';")

print("== the events of the game reach the layer ==")
rt.eval('sceneTree.nodes.get("overlay")._handleAction("title", "startRun"); return "ok";')
rt.continue_frames(4)
# The blade needs a target, so a monster stands on the field.
rt.eval(
    "const d = sceneTree.nodes.get('wave_director');"
    "d.debugSpawn('charger', 1300, 900, {hp: 100});"
    "return 'ok';"
)
rt.continue_frames(2)
before = rt.state()["audio"]["attempts"]
# The starter skill of the run is drawn from the six active skills (task 009,
# the default is "random"), so the cast uses the skill the run really owns
# instead of a hard coded one.
cast_skill = rt.eval(
    "const b = sceneTree.nodes.get('build_state');"
    "const m = sceneTree.nodes.get('game_manager');"
    "const levels = (b.runtimeState && b.runtimeState().skills) || {};"
    "const own = Object.keys(levels).filter(id => (levels[id] || 0) > 0);"
    "return own.length ? own[0] : (m.starterSkillResolved || 'returning_blades');"
)
rt.eval(
    "const s = sceneTree.nodes.get('skill_system');"
    "s.debugCast(%s);"
    "return 'ok';" % json.dumps(cast_skill)
)
rt.continue_frames(4)
after_cast = rt.state()["audio"]
check(after_cast["attempts"] > before,
      f"a skill cast reaches the audio layer ({before} -> {after_cast['attempts']}, "
      f"cast {cast_skill})")
dump("audio_state.json", after_cast)

print("== a frame cannot stack an unbounded number of sounds ==")
budget = rt.state()["audio"]["soundsPerFrame"]
rt.eval(
    "const a = sceneTree.nodes.get('audio_manager');"
    "for (let i = 0; i < 40; i++) a.play('hit');"
    "return 'ok';"
)
rt.continue_frames(1)
played = rt.state()["audio"]["played"]
check(played <= budget + 1,
      f"the frame budget holds ({played} sounds for a budget of {budget})")
# The headless browser refuses to start the audio context (the autoplay
# policy needs a user gesture), so the sounds are counted but never heard.
# The wiring is what this suite proves.
check(rt.state()["audio"]["attempts"] > after_cast["attempts"],
      "the sound events are counted even when the browser stays silent")

print("== the console stays clean ==")
errors = rt.console_errors()
check(not errors, f"the console has no errors ({errors})")
print("AUDIO_OK")
