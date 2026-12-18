"""Shared helper for the project regression tests.

Every test drives a live runtime over the documented Runtime REST API
(`.vibegame/spec/engine/index.md` -> "REST API"). The endpoint lives on the
same host and port as the game runtime, so a test only needs PORT.

Nothing here sleeps: frames are advanced with `continue -f N` so the same N
always produces the same state.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request


class Runtime:
    def __init__(self, port):
        self.port = str(port)
        self.base = f"http://127.0.0.1:{self.port}/api/runtime"

    # === transport ===

    def _request(self, method, endpoint, payload=None, raw=False):
        url = f"{self.base}/{endpoint}"
        data = json.dumps(payload).encode() if payload is not None else None
        request = urllib.request.Request(url, data=data, method=method)
        if data is not None:
            request.add_header("Content-Type", "application/json")
        # Never route runtime traffic through an HTTP proxy.
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            # The runtime clock advances one frame per websocket round trip
            # (~0.3s per frame in this environment), so a long continue needs a
            # generous timeout.
            with opener.open(request, timeout=600) as response:
                body = response.read()
        except urllib.error.HTTPError as err:
            raise RuntimeError(f"{method} {endpoint} -> HTTP {err.code}: {err.read()[:400]}") from err
        if raw:
            return body
        try:
            return json.loads(body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return body.decode("utf-8", "replace")

    # === controller ===

    def activate(self):
        return self._request("POST", "activate")

    def deactivate(self):
        return self._request("POST", "deactivate")

    def continue_frames(self, frames):
        return self._request("POST", "continue", {"frames": int(frames)})

    def status(self):
        return self._request("GET", "status")

    # === input ===

    def hold(self, action):
        return self._request("POST", "input", {"action": action, "held": True})

    def release(self, action):
        return self._request("POST", "input", {"action": action, "held": False})

    def tap(self, action):
        return self._request("POST", "input", {"action": action})

    # === inspection ===

    def eval(self, code):
        result = self._request("POST", "eval", {"code": code})
        if isinstance(result, dict) and "result" in result:
            return result["result"]
        return result

    def state(self):
        return self.eval('return sceneTree.nodes.get("game_manager").runtimeState()')

    def player(self):
        return self.eval('return sceneTree.nodes.get("player").runtimeState()')

    def screenshot(self, path):
        data = self._request("GET", "screenshot", raw=True)
        with open(path, "wb") as handle:
            handle.write(data)
        return path

    def console_errors(self):
        result = self._request("GET", "console?level=error")
        if isinstance(result, dict):
            return result.get("entries", [])
        return []

    def network(self):
        """The requests the browser made (the runtime records them).

        The Resource Timing API is not usable in the harness: the fake clock
        replaces `performance.getEntries*` with a no-op, so the entry list is
        always empty.  The network log of the runtime is the honest source.
        """
        result = self._request("GET", "network")
        if isinstance(result, dict):
            return result.get("entries", [])
        return []

    def lock_skill(self, skill_id):
        """Lock a skill (level 0) and park its cooldown.

        A run starts with the returning blade at Lv1 and the blade cuts every
        monster that stands inside its ring. A test that measures the damage
        of another skill therefore has to lock the blade first, otherwise it
        measures the sum of two skills.
        """
        return self.eval(
            "const s = sceneTree.nodes.get('skill_system');"
            "s.debugSetSkillLevel('%s', 0);"
            "s.debugSetCooldown('%s', 999);"
            "return 'ok';" % (skill_id, skill_id)
        )

    def unlock_skill(self, skill_id, level=1):
        """Give a skill a level again and free its cooldown.

        The mirror of lock_skill(): a suite that locked a skill to measure
        something else has to be able to switch it back on.
        """
        return self.eval(
            "const s = sceneTree.nodes.get('skill_system');"
            "s.debugSetSkillLevel('%s', %d);"
            "s.debugSetCooldown('%s', 0);"
            "return 'ok';" % (skill_id, int(level), skill_id)
        )

    # === menus ===

    def menu_button(self, menu, action):
        """{label, disabled} of a menu button, or None when it does not exist."""
        return self.eval(
            "const b = document.querySelector('#vg-menu-%s-outer [data-action=\"%s\"]');"
            "return b ? {label: b.textContent, disabled: b.disabled} : null;"
            % (menu, action)
        )

    def press(self, menu, action):
        """Run the action a menu button is wired to.

        Runtime control installs a capture-phase blocker for click events
        (engine/RuntimeClock.js) so injected input stays deterministic and a
        real .click() never reaches the DOM listener. The DOM contract is
        asserted with menu_button(); this calls the exact handler the button
        is bound to.
        """
        return self.eval(
            'sceneTree.nodes.get("overlay")._handleAction("%s", "%s"); return "ok";'
            % (menu, action)
        )

    def real_click(self, selector, index=0):
        """Click a real DOM element and let the page's own listener run.

        Runtime control installs a capture-phase blocker for click events
        (engine/RuntimeClock.js) so injected input stays deterministic. The
        blocker lets the event through while `clock.dispatching` is raised,
        exactly like touch_pointer() does for synthetic pointer events.

        This is the only way to prove that a menu button is really wired: the
        `_handleAction()` shortcut of press() runs the handler without the
        button, so a button without a listener still looks like it works.
        """
        return self.eval(
            """
            const nodes = document.querySelectorAll(%s);
            if (!nodes.length) return 'NO_NODE';
            const el = nodes[%d];
            if (!el) return 'NO_NODE';
            const clock = window.__vibegameClock;
            clock.dispatching = true;
            el.click();
            clock.dispatching = false;
            return 'clicked';
            """ % (json.dumps(selector), int(index))
        )

    def real_click_text(self, menu, label):
        """Click the button with this label inside a menu (a real DOM click).

        Returns 'NO_NODE' when no button of that menu carries the label, so a
        renamed button fails loudly instead of silently clicking nothing.
        """
        return self.eval(
            """
            const root = document.querySelector('#vg-menu-%s-outer');
            const scope = root || document;
            const wanted = %s;
            const buttons = Array.from(scope.querySelectorAll('button'));
            const button = buttons.find(b => (b.textContent || '').trim() === wanted)
                || buttons.find(b => (b.textContent || '').trim().includes(wanted));
            if (!button) return 'NO_NODE';
            const clock = window.__vibegameClock;
            clock.dispatching = true;
            button.click();
            clock.dispatching = false;
            return 'clicked';
            """ % (menu, json.dumps(label))
        )

    def refresh(self, attempts=3):
        """Reload the page and wait until the game is ready again.

        The reload boots the whole game in a software renderer, so on a
        loaded machine the broker can give up before the runtime clock is
        up ("Runtime clock initialization did not complete"). The refresh is
        therefore retried a few times - the game time never moves during the
        wait, so a retry cannot change the result of a test.
        """
        last = None
        for attempt in range(attempts):
            try:
                return self._request("POST", "refresh")
            except RuntimeError as err:
                last = err
                if attempt + 1 < attempts:
                    time.sleep(2)
        if last is not None:
            raise last
        return None

    def reset(self):
        """Reload the page and take runtime control, so a suite starts clean.

        The difficulty tier lives in the browser storage, not in the game
        state: a suite that clicks 行沙 on the title screen would otherwise
        change the numbers of every suite that runs after it (the sandbox
        tier scales the damage and the experience). The design baseline is
        restored here, so every suite starts from the same baseline.
        """
        self.refresh()
        self.activate()
        try:
            self.eval(
                "sceneTree.nodes.get('game_manager').setDifficultyTier('normal');"
                " return 'ok';"
            )
        except RuntimeError:
            # A boot that is not ready yet is not a failure: the next reset
            # (or the suite itself) pins the tier again.
            pass

    def touch_pointer(self, pointer_id, phase, lx, ly, target="touch-zone-left"):
        """Dispatch one synthetic pointer event on a touch control.

        Coordinates are logical (960x540) pixels. Runtime control blocks real
        pointer events (engine/RuntimeClock.js installs a capture-phase
        blocker so injected input stays deterministic), so the clock's
        `dispatching` flag is raised for the synthetic sequence, exactly like
        the runtime host does for its own injected events.
        """
        return self.eval(
            """
            const el = document.getElementById('%s');
            if (!el) return 'NO_ELEMENT';
            const rect = sceneTree.ui.root.getBoundingClientRect();
            const clientX = rect.left + %f * (rect.width / 960);
            const clientY = rect.top + %f * (rect.height / 540);
            const clock = window.__vibegameClock;
            const event = new PointerEvent('%s', {
              pointerId: %d, clientX, clientY,
              bubbles: true, cancelable: true, isPrimary: true, pointerType: 'touch'
            });
            clock.dispatching = true;
            el.dispatchEvent(event);
            clock.dispatching = false;
            return 'sent';
            """
            % (target, lx, ly, phase, pointer_id)
        )

    def key(self, key, code=None, event_type="keydown"):
        """Dispatch a synthetic keyboard event on the window.

        Like touch_pointer(), the clock's `dispatching` flag is raised so the
        runtime control blocker lets the event through.
        """
        return self.eval(
            """
            const clock = window.__vibegameClock;
            const event = new KeyboardEvent('%s', {
              key: '%s', code: '%s', bubbles: true, cancelable: true
            });
            clock.dispatching = true;
            window.dispatchEvent(event);
            clock.dispatching = false;
            return 'sent';
            """
            % (event_type, key, code or key)
        )


def fail(message):
    print(f"FAIL: {message}", file=sys.stderr)
    sys.exit(1)


def check(condition, message):
    if not condition:
        fail(message)
    print(f"  ok  {message}")


def close_to(actual, expected, tolerance, label):
    check(
        abs(actual - expected) <= tolerance,
        f"{label}: {actual:.2f} ~= {expected} (+/- {tolerance})",
    )
