"""Shared runtime + evidence helpers for the mobile-verification assert files.

Phase A never starts the runtime, so the exact helper API of
``mobilekit.py`` / ``vgrt.py`` could not be exercised here.  This module
resolves a backend by introspection (mobilekit first, then vgrt) and exposes
one small, stable surface:

    rt = rev2compat.Runtime()
    rt.reset()
    rt.eval(js)            -> JSON value
    rt.state()             -> dict
    rt.screenshot(path)    -> path
    rt.start_combat()      -> bool
    rt.advance(frames)     -> bool
    rt.dump(name, obj)     -> path of evidence/<name>.json
    rev2compat.EVIDENCE_DIR

If no backend can be resolved the Runtime raises ``RuntimeUnavailable`` and
the assert files turn that into a loud failure instead of a silent pass.
"""

import base64
import importlib
import inspect
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.normpath(os.path.join(HERE, os.pardir, "lib"))
for _p in (HERE, LIB):
    if _p not in sys.path:
        sys.path.insert(0, _p)

EVIDENCE_DIR = os.path.join(HERE, "evidence")


class RuntimeUnavailable(RuntimeError):
    """No usable runtime backend could be resolved."""


def _port():
    argv = sys.argv[1:]
    for i, a in enumerate(argv):
        try:
            if a == "--port" and i + 1 < len(argv):
                return int(argv[i + 1])
            if a.startswith("--port="):
                return int(a.split("=", 1)[1])
        except ValueError:
            pass
    try:
        return int(os.environ.get("PORT") or 0)
    except (TypeError, ValueError):
        return 0


def _decode(raw):
    if raw is None or isinstance(raw, (dict, list, int, float, bool)):
        return raw
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode("utf-8", "replace")
    if isinstance(raw, str):
        text = raw.strip()
        try:
            return json.loads(text)
        except (ValueError, TypeError):
            return raw
    return raw


def _classes_with(mod, required):
    found = []
    for name, obj in list(vars(mod).items()):
        if not isinstance(obj, type):
            continue
        # Only the classes the module defines itself. `mobilekit` re-exports
        # `vgrt.Runtime` (`from vgrt import Runtime`), and that re-export
        # would win the race: it has `reset` + `eval` but no `start_combat`,
        # so the backend silently degraded to the thinner transport.
        if obj.__module__ != mod.__name__:
            continue
        if all(hasattr(obj, m) for m in required):
            found.append((name, obj))
    return found


def _build(cls, name):
    try:
        sig = inspect.signature(cls)
    except (TypeError, ValueError):
        return cls()
    args = []
    kwargs = {}
    for pname, par in sig.parameters.items():
        if pname == "self":
            continue
        if par.kind in (par.VAR_POSITIONAL, par.VAR_KEYWORD):
            continue
        low = pname.lower()
        value = None
        if "port" in low:
            value = _port()
        elif ("evidence" in low or "outdir" in low or "out_dir" in low
              or "outpath" in low or "out_dir" in low):
            value = EVIDENCE_DIR
        elif ("name" in low or "label" in low or "title" in low or "suite" in low):
            value = name
        elif "url" in low or "base" in low or "endpoint" in low:
            value = "http://127.0.0.1:%d" % _port()
        if value is None:
            if par.default is not inspect.Parameter.empty:
                continue
            raise RuntimeUnavailable(
                "cannot construct %s: unknown required parameter %r"
                % (cls.__name__, pname))
        if par.kind == par.POSITIONAL_ONLY:
            args.append(value)
        else:
            kwargs[pname] = value
    return cls(*args, **kwargs)


class Runtime(object):
    def __init__(self, name="mobile_verify", backend=None):
        self.name = name
        self.backend = backend if backend is not None else self._resolve(name)

    def _resolve(self, name):
        problems = []
        for modname in ("mobilekit", "vgrt"):
            try:
                mod = importlib.import_module(modname)
            except Exception as exc:
                problems.append("%s: import failed (%s)" % (modname, exc))
                continue
            for required in (("reset", "eval"), ("reset", "eval_dom"), ("eval",)):
                for cname, cls in _classes_with(mod, required):
                    try:
                        inst = _build(cls, name)
                    except Exception as exc:
                        problems.append("%s.%s: %s" % (modname, cname, exc))
                        continue
                    if hasattr(inst, "eval") or hasattr(inst, "eval_dom"):
                        return inst
        raise RuntimeUnavailable("no usable runtime backend (%s)" % "; ".join(problems))

    # -- primitives ---------------------------------------------------
    def eval(self, js):
        fn = getattr(self.backend, "eval", None) or getattr(self.backend, "eval_dom", None)
        if fn is None:
            raise RuntimeUnavailable("backend %s has no eval()" % type(self.backend).__name__)
        return _decode(fn(js))

    def reset(self):
        fn = getattr(self.backend, "reset", None)
        if callable(fn):
            fn()
            return True
        return False

    def state(self):
        for attr in ("state", "runtime_state", "snapshot"):
            fn = getattr(self.backend, attr, None)
            if callable(fn):
                try:
                    value = _decode(fn())
                    if value:
                        return value
                except Exception:
                    pass
        return self.eval(
            "var tree = window.sceneTree || (typeof sceneTree !== 'undefined' ? sceneTree : null);"
            "if (!tree || !tree.nodes) return null;"
            "var n = tree.nodes.get('game_manager') || tree.nodes.get('GameManager');"
            "return (n && n.runtimeState) ? n.runtimeState() : null;")

    def screenshot(self, path):
        fn = getattr(self.backend, "screenshot", None)
        if callable(fn):
            try:
                result = fn(path)
            except TypeError:
                try:
                    result = fn(path=path)
                except TypeError:
                    result = fn()
            if isinstance(result, str) and result:
                return result
            return path
        data = self.eval(
            "var c = document.querySelector('canvas');"
            "return c ? c.toDataURL('image/png') : null;")
        if isinstance(data, str) and data.startswith("data:image"):
            raw = base64.b64decode(data.split(",", 1)[1])
            folder = os.path.dirname(path)
            if folder:
                os.makedirs(folder, exist_ok=True)
            with open(path, "wb") as handle:
                handle.write(raw)
            return path
        raise RuntimeUnavailable("no screenshot backend available")

    def start_combat(self):
        for attr in ("start_combat", "start_game", "enter_combat", "begin_game"):
            fn = getattr(self.backend, attr, None)
            if callable(fn):
                try:
                    fn()
                except TypeError:
                    fn()
                time.sleep(0.2)
                return True
        return False

    def advance(self, frames=1):
        for attr in ("continue", "advance", "step", "frames", "tick"):
            fn = getattr(self.backend, attr, None)
            if callable(fn):
                try:
                    fn(frames)
                except TypeError:
                    try:
                        fn(frames=frames)
                    except TypeError:
                        fn()
                return True
        return False

    def wait(self, seconds=0.3):
        fn = getattr(self.backend, "wait", None)
        if callable(fn):
            try:
                fn(seconds)
                return
            except TypeError:
                pass
        time.sleep(seconds)

    # -- evidence -----------------------------------------------------
    def dump(self, name, obj):
        os.makedirs(EVIDENCE_DIR, exist_ok=True)
        target = name if name.endswith(".json") else name + ".json"
        path = os.path.join(EVIDENCE_DIR, target)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(obj, handle, ensure_ascii=False, indent=2, default=str)
        return path


class Checker(object):
    def __init__(self, title):
        self.title = title
        self.failures = []
        self.notes = []

    def check(self, ok, message, detail=None):
        ok = bool(ok)
        print(("PASS " if ok else "FAIL ") + message)
        if not ok:
            self.failures.append({"check": message, "detail": detail})
        return ok

    def note(self, message):
        self.notes.append(message)
        print("NOTE " + message)

    def finish(self):
        print("%s: %d failure(s)" % (self.title, len(self.failures)))
        return 0 if not self.failures else 1
