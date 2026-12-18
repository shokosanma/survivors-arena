"""Shared fixtures for the mobile verification suite (task 011).

The REST transport lives in `tests/lib/vgrt.py`; this module only adds the
fixtures the mobile suite needs:

  * a title -> combat helper,
  * a frame budget that follows the runtime clock, so a "3 second" wait is
    always the same number of frames and a rerun produces the same state,
  * the DOM measuring helpers (CSS px vs screen px, the UI scale, the safe
    area probe).

Nothing here sleeps: the game time only moves through `continue -f N`, and
every wait is expressed in game seconds that are converted into frames with
the live clock interval.
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from vgrt import Runtime, check, close_to, fail  # noqa: E402,F401

LOGICAL_WIDTH = 960
LOGICAL_HEIGHT = 540

# Helpers that every DOM measurement needs. They are prepended to the eval
# bodies, so the assertions stay readable.
#
# `__cssBox` returns the size of an element in **CSS px** (the size before
# the UI transform), because `getComputedStyle` reports the layout size and
# not the scaled one. `getBoundingClientRect` reports the **screen px**.
# `__uiScale` is the factor between the two: the UI root is scaled by
# `transform: scale(canvasWidth / 960)` (engine/UiLayer.js), and D7 publishes
# that factor as the CSS variable `--ui-scale`.
DOM_HELPERS = """
const __num = (v) => { const n = parseFloat(v); return Number.isFinite(n) ? n : null; };
const __cssBox = (el) => {
  if (!el) return null;
  const cs = getComputedStyle(el);
  const rect = el.getBoundingClientRect();
  const width = Math.max(__num(cs.width) || 0, __num(cs.minWidth) || 0, el.offsetWidth);
  const height = Math.max(__num(cs.height) || 0, __num(cs.minHeight) || 0, el.offsetHeight);
  return {
    width, height,
    minWidth: __num(cs.minWidth), minHeight: __num(cs.minHeight),
    cssWidth: __num(cs.width), cssHeight: __num(cs.height),
    rect: {x: rect.x, y: rect.y, left: rect.left, top: rect.top,
           right: rect.right, bottom: rect.bottom, w: rect.width, h: rect.height},
  };
};
const __uiRoot = () => document.getElementById('vibegame-ui');
const __uiScale = () => {
  const root = __uiRoot();
  if (!root) return null;
  const raw = getComputedStyle(root).getPropertyValue('--ui-scale').trim();
  const n = parseFloat(raw);
  return Number.isFinite(n) && n > 0 ? n : null;
};
const __transformScale = () => {
  const root = __uiRoot();
  if (!root) return null;
  const t = getComputedStyle(root).transform;
  if (!t || t === 'none') return null;
  try { return new DOMMatrixReadOnly(t).a; } catch (e) { return null; }
};
const __safeProbe = () => document.getElementById('vg-safe-probe') || Array.from(document.body.children).find(
  (el) => (el.getAttribute('style') || '').includes('safe-area-inset-top')) || null;
// The rendered box in **screen px** (what a finger touches).
const __rectOf = (el) => {
  if (!el) return null;
  const r = el.getBoundingClientRect();
  return {x: r.x, y: r.y, left: r.left, top: r.top, right: r.right, bottom: r.bottom,
          w: r.width, h: r.height};
};
// The layout box in **CSS px** (before the UI transform) - only used to
// explain a result, never to assert a finger size.
const __cssOf = (el) => {
  if (!el) return null;
  const cs = getComputedStyle(el);
  return {width: __num(cs.width), height: __num(cs.height),
          minWidth: __num(cs.minWidth), minHeight: __num(cs.minHeight)};
};
const __menuOuter = (menu) => document.querySelector('#vg-menu-' + menu + '-outer');
const __menuOuters = () => Array.from(
  document.querySelectorAll('div[id^="vg-menu-"][id$="-outer"]'));
"""


class Suite:
    """A mobile assertion file on top of the shared runtime transport."""

    def __init__(self, evidence_dir):
        self.rt = Runtime(os.environ["PORT"])
        self.evidence_dir = evidence_dir
        os.makedirs(self.evidence_dir, exist_ok=True)

    # === evidence ===

    def dump(self, name, value):
        path = os.path.join(self.evidence_dir, name)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(value, handle, indent=2, ensure_ascii=False)
        return value

    def mark(self, name, value):
        """Append one record to the evidence log."""
        path = os.path.join(self.evidence_dir, "snapshot.jsonl")
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps({"name": name, "value": value}, ensure_ascii=False) + "\n")

    def screenshot(self, name):
        path = os.path.join(self.evidence_dir, name)
        self.rt.screenshot(path)
        return path

    # === fixtures ===

    def reset(self):
        """Reload the page and take runtime control (every file starts here)."""
        self.rt.reset()

    def advance(self, frames=1):
        """Advance `frames` game frames."""
        return self.rt.continue_frames(frames)

    def start_combat(self, frames=6):
        """Title -> combat, then let the first spawns settle."""
        self.rt.eval(
            'sceneTree.nodes.get("overlay")._handleAction("title", "startRun"); return "ok";'
        )
        self.rt.continue_frames(frames)
        return frames

    def state(self):
        return self.rt.state()

    def player(self):
        return self.rt.player()

    def touch(self):
        """The touch controls state (`touch_debug` + the dash fields)."""
        return self.rt.eval("return sceneTree.nodes.get('touch_controls').runtimeState();")

    def quality(self):
        """The quality manager state (tier, counters, the debug hook)."""
        return self.rt.eval("return sceneTree.nodes.get('quality_manager').runtimeState();")

    def press(self, action, menu):
        """Press a menu button: assert the DOM contract, then run its action."""
        button = self.rt.menu_button(menu, action)
        check(button is not None, "the %s menu has a [%s] button" % (menu, action))
        self.rt.press(menu, action)
        return button

    def set_viewport(self, width, height):
        """Emulate a device size (the browser window itself cannot be resized)."""
        return self.rt.eval(
            "Object.defineProperty(window, 'innerWidth', {value: %d, configurable: true});"
            "Object.defineProperty(window, 'innerHeight', {value: %d, configurable: true});"
            "window.dispatchEvent(new Event('resize'));"
            "window.dispatchEvent(new Event('orientationchange'));"
            "return true;" % (width, height)
        )

    # === timing ===

    def frame_interval(self):
        """The runtime clock interval in milliseconds (one frame)."""
        value = self.rt.eval("return window.__vibegameClock.state().interval;")
        try:
            interval = float(value)
        except (TypeError, ValueError):
            interval = 0.0
        return interval if interval > 0 else 1000.0 / 60.0

    def frames_for(self, seconds, margin=6):
        """The number of frames that covers `seconds` of game time."""
        return int(seconds * 1000.0 / self.frame_interval()) + margin

    def wait(self, seconds):
        """Advance `seconds` of game time."""
        frames = self.frames_for(seconds)
        self.rt.continue_frames(frames)
        return frames

    def wait_until(self, predicate_js, seconds, step=0.2):
        """Advance until the browser side predicate is true (bounded budget)."""
        limit = max(1, int(seconds / step))
        for _ in range(limit):
            if self.rt.eval("return (%s);" % predicate_js):
                return True
            self.rt.continue_frames(self.frames_for(step))
        return bool(self.rt.eval("return (%s);" % predicate_js))

    # === DOM ===

    def eval_dom(self, body):
        """Run a DOM measurement with the shared helpers in scope."""
        return self.rt.eval(DOM_HELPERS + "\n" + body)

    def eval(self, body):
        """Run a script in the page, without the DOM helpers.

        `eval_dom` prepends the measuring helpers; this one does not, so a
        body that declares the same names would not collide.
        """
        return self.rt.eval(body)
