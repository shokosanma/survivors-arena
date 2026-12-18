#!/usr/bin/env python3
"""PRD §8 / §10 / §12 -- 手机尺度下的绘制盒 / 命中区 / 命中区互不重叠。

Phase A 修订 2（lead 口径，用户反馈「ui 尺寸还是之前的好」）：

1. 绘制盒尺寸在三种尺度下必须保持不变（逻辑 px）：
       闪避键 64x64、覆盖层菜单按钮 高 46 / 宽 240、HUD 暂停键 44x44
2. 命中区扩展层必须够大（屏幕 px）：
       闪避键 >= 56（直径）、覆盖层菜单按钮 高 >= 44、HUD 暂停键 >= 44
3. 命中区互不重叠：elementFromPoint 四角 + 中心必须落回本按钮
4. 守门断言：覆写 --ui-scale **并**覆写 #vibegame-ui 与菜单遮罩 outer 的
   transform，量完 finally 精确复原。

用法：PORT=<port> python3 assert_touch_scale.py
退出码 0 = 通过，1 = 失败。证据落在 tests/test_mobile_verify/evidence/。
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import rev2compat
from rev2compat import Checker

# 名称 -> 覆盖值；None 表示不覆写（桌面当前状态）
SCALES = (("desktop", None), ("phone_landscape", 0.7222), ("phone_portrait", 0.4063))

DRAW_SPEC = {
    "dash": {"w": 64.0, "h": 64.0, "tol": 2.0, "w_tol": 2.0},
    "menu": {"w": 240.0, "h": 46.0, "tol": 2.0, "w_tol": 12.0},
    "hud_pause": {"w": 44.0, "h": 44.0, "tol": 2.0, "w_tol": 2.0},
}

HIT_MIN = {"dash": 56.0, "menu": 44.0, "hud_pause": 44.0}
KIND_LABEL = {"dash": "闪避键", "menu": "覆盖层菜单按钮", "hud_pause": "HUD 暂停键"}

PROBE_JS = r"""
(function(){
  var SCALE = __SCALE__;
  var snapshot = [];

  function cssOf(el){ return window.getComputedStyle(el); }
  function rectOf(el){ var r = el.getBoundingClientRect(); return {x:r.x, y:r.y, w:r.width, h:r.height}; }
  function alphaOf(color){
    if(!color) return 1;
    if(color === 'transparent') return 0;
    var m = /rgba?\(([^)]+)\)/.exec(color);
    if(!m) return 1;
    var parts = m[1].split(',');
    var a = parts.length >= 4 ? parseFloat(parts[3]) : 1;
    return isNaN(a) ? 1 : a;
  }
  function selectorOf(el){
    var s = el.tagName.toLowerCase();
    if(el.id) s += '#' + el.id;
    var cls = (el.className && typeof el.className === 'string') ? el.className.trim() : '';
    if(cls) s += '.' + cls.split(/\s+/).filter(Boolean).join('.');
    return s;
  }
  function isVisible(el){
    var r = el.getBoundingClientRect();
    var s = cssOf(el);
    if(!(r.width > 0 && r.height > 0)) return false;
    if(s.display === 'none' || s.visibility === 'hidden') return false;
    if(parseFloat(s.opacity || '1') < 0.01) return false;
    return true;
  }

  // 命中区扩展层探测：按钮内（其次同级）position:absolute 的透明层 / class 含 hit
  function findHitLayer(btn){
    var bRect = rectOf(btn);
    var pool = [];
    function consider(el, relation){
      var s = cssOf(el);
      var r = rectOf(el);
      if(!(r.w > 0 && r.h > 0)) return;
      var raw = (el.className && typeof el.className === 'string' ? el.className : '') + ' ' + (el.id || '');
      var named = /hit/i.test(raw);
      var absolute = (s.position === 'absolute' || s.position === 'fixed');
      if(!absolute) return;
      var alpha = alphaOf(s.backgroundColor);
      if(!named && alpha >= 0.03) return;
      var bigger = (r.w > bRect.w + 0.5) || (r.h > bRect.h + 0.5);
      var covers = (r.w >= bRect.w - 0.5) && (r.h >= bRect.h - 0.5);
      pool.push({el: el, named: named, alpha: alpha, bigger: bigger, covers: covers,
                relation: relation, area: r.w * r.h});
    }
    Array.prototype.forEach.call(btn.querySelectorAll('*'), function(el){ consider(el, 'child'); });
    var parent = btn.parentElement;
    if(parent){
      Array.prototype.forEach.call(parent.children, function(el){ if(el !== btn) consider(el, 'sibling'); });
    }
    if(!pool.length) return null;
    pool.sort(function(a, b){
      if(a.named !== b.named) return a.named ? -1 : 1;
      if(a.bigger !== b.bigger) return a.bigger ? -1 : 1;
      if(a.covers !== b.covers) return a.covers ? -1 : 1;
      return b.area - a.area;
    });
    var best = pool[0];
    return {el: best.el, selector: selectorOf(best.el), named: best.named, alpha: best.alpha,
            bigger: best.bigger, covers: best.covers, relation: best.relation};
  }

  function probePoints(el, owner){
    var r = rectOf(el);
    var cx = r.x + r.w / 2, cy = r.y + r.h / 2;
    var pts = [];
    // A round target (the dash button) does not own the corners of its
    // bounding box - the border radius clips them. Probing the corners of
    // a circle would test a place the finger can never reach, so the
    // circle itself is probed: four cardinal points and four diagonals.
    var round = isRound(el, owner);
    if(round){
      var rad = Math.min(r.w, r.h) / 2 - Math.min(2, r.w / 4, r.h / 4);
      var diag = rad * 0.6;
      pts.push([cx, cy - rad, 'n']);
      pts.push([cx + rad, cy, 'e']);
      pts.push([cx, cy + rad, 's']);
      pts.push([cx - rad, cy, 'w']);
      pts.push([cx + diag, cy - diag, 'ne']);
      pts.push([cx - diag, cy - diag, 'nw']);
      pts.push([cx - diag, cy + diag, 'sw']);
      pts.push([cx + diag, cy + diag, 'se']);
    } else {
      var inset = Math.min(2, r.w / 4, r.h / 4);
      pts.push([r.x + inset, r.y + inset, 'tl']);
      pts.push([r.x + r.w - inset, r.y + inset, 'tr']);
      pts.push([r.x + inset, r.y + r.h - inset, 'bl']);
      pts.push([r.x + r.w - inset, r.y + r.h - inset, 'br']);
    }
    pts.push([cx, cy, 'center']);
    return pts.map(function(p){
      var hit = document.elementFromPoint(p[0], p[1]);
      var own = !!(hit && (el.contains(hit) || owner.contains(hit)));
      var other = null;
      if(hit && hit.closest){
        var otherBtn = hit.closest('button, [role="button"]');
        if(otherBtn && otherBtn !== owner) other = selectorOf(otherBtn);
      }
      return {label: p[2], x: p[0], y: p[1],
              hit: hit ? selectorOf(hit) : null, own: own, other: other};
    });
  }

  // The radius of an element, in px (a percentage radius is resolved by
  // getComputedStyle).
  function radiusOf(el){
    var s = cssOf(el);
    var r = parseFloat(s.borderTopLeftRadius);
    return isFinite(r) ? r : 0;
  }

  // Is the target a disc? A disc is clipped by its own border radius (and
  // by the radius of the button around it), so only the circle is tappable.
  function isRound(el, owner){
    var r = rectOf(el);
    var lim = Math.min(r.w, r.h) / 2;
    if(!(lim > 0)) return false;
    var rad = Math.max(radiusOf(el), owner ? radiusOf(owner) : 0);
    return rad >= lim - 0.5;
  }

  // Scroll the nearest scrollable ancestor so that the target sits in the
  // middle of it. `scrollIntoView` would scroll the window as well, which
  // shifts the whole canvas and makes every later measurement wrong.
  function scrollIntoPanel(el){
    var node = el.parentElement;
    while(node && node !== document.body && node !== document.documentElement){
      var s = cssOf(node);
      if(/(auto|scroll)/.test(s.overflowY) && node.scrollHeight > node.clientHeight + 1){
        var r = rectOf(el), nr = rectOf(node);
        var scale = node.clientHeight ? (nr.h / node.clientHeight) : 1;
        if(!(scale > 0)) scale = 1;
        node.scrollTop += ((r.y + r.h / 2) - (nr.y + nr.h / 2)) / scale;
        return true;
      }
      node = node.parentElement;
    }
    return false;
  }

  function describe(btn, kind, index){
    var s = cssOf(btn);
    var info = findHitLayer(btn);
    // A button that is scrolled out of an overflowing panel is scrolled
    // back into view first: the player has to be able to reach it with a
    // finger, so the probe has to happen where the player would tap.
    if(info) scrollIntoPanel(info.el);
    var d = {
      kind: kind,
      index: (index === undefined || index === null) ? null : index,
      selector: selectorOf(btn),
      id: btn.id || '',
      cls: (btn.className && typeof btn.className === 'string') ? btn.className : '',
      text: (btn.textContent || '').trim().slice(0, 24),
      visible: isVisible(btn),
      logical: {w: btn.offsetWidth, h: btn.offsetHeight},
      cssSize: {w: parseFloat(s.width) || 0, h: parseFloat(s.height) || 0},
      screen: rectOf(btn),
      hit: null
    };
    if(info){
      var hs = cssOf(info.el);
      d.hit = {
        selector: info.selector, named: info.named, relation: info.relation,
        bigger: info.bigger, covers: info.covers, alpha: info.alpha,
        logical: {w: info.el.offsetWidth, h: info.el.offsetHeight},
        screen: rectOf(info.el),
        style: {position: hs.position, background: hs.backgroundColor,
                pointerEvents: hs.pointerEvents, zIndex: hs.zIndex, opacity: hs.opacity},
        points: probePoints(info.el, btn)
      };
    }
    return d;
  }

  function firstMatch(list){
    for(var i = 0; i < list.length; i++){
      var el = document.querySelector(list[i]);
      if(el) return el;
    }
    return null;
  }

  // ---- 覆写缩放（守门断言用） ----
  if(SCALE !== null){
    var varTargets = [];
    function addVarTarget(el){
      if(!el) return;
      // The same element can be found twice (the root is listed explicitly
      // and it also carries an inline --ui-scale). A duplicate would be
      // snapshotted a second time - after the override - and the restore
      // would then put the override back instead of the original value.
      if(varTargets.indexOf(el) !== -1) return;
      varTargets.push(el);
    }
    var docEl = document.documentElement;
    var rootEl = document.getElementById('game-container');
    var uiEl = document.getElementById('vibegame-ui');
    addVarTarget(docEl); addVarTarget(rootEl); addVarTarget(uiEl);
    Array.prototype.forEach.call(document.querySelectorAll('*'), function(el){
      if(el.style && el.style.getPropertyValue('--ui-scale') !== '') addVarTarget(el);
    });
    varTargets.forEach(function(el){
      snapshot.push({t: 'var', el: el, prop: '--ui-scale', value: el.style.getPropertyValue('--ui-scale')});
      el.style.setProperty('--ui-scale', String(SCALE));
    });
    var scaled = [];
    Array.prototype.forEach.call(document.querySelectorAll('*'), function(el){
      var t = el.style ? el.style.transform : '';
      if(t && /scale\s*\(/.test(t)) scaled.push(el);
    });
    scaled.forEach(function(el){
      snapshot.push({t: 'transform', el: el, value: el.style.transform});
      el.style.transform = 'scale(' + SCALE + ')';
    });
    if(uiEl && scaled.indexOf(uiEl) === -1){
      snapshot.push({t: 'transform', el: uiEl, value: uiEl.style.transform});
      uiEl.style.transform = 'scale(' + SCALE + ')';
    }
  }

  // ---- 测量 ----
  var out = {scale: SCALE, missing: [], targets: [], uiScale: null, menuSelector: null,
             restoreErrors: [], savedCount: snapshot.length};

  var rootEl2 = document.getElementById('game-container');
  var uiEl2 = document.getElementById('vibegame-ui');
  out.uiScale = {
    root: rootEl2 ? cssOf(rootEl2).getPropertyValue('--ui-scale').trim() : null,
    doc: cssOf(document.documentElement).getPropertyValue('--ui-scale').trim(),
    ui: uiEl2 ? cssOf(uiEl2).getPropertyValue('--ui-scale').trim() : null
  };

  var dash = firstMatch(['#touch-dash', '[data-action="dash"]', '.touch-dash', '#touch-controls #touch-dash']);
  if(dash) out.targets.push(describe(dash, 'dash')); else out.missing.push('dash');

  var pause = firstMatch(['#hud-pause', '[data-action="pause"]', '.hud-pause']);
  if(pause) out.targets.push(describe(pause, 'hud_pause')); else out.missing.push('hud_pause');

  var menuCands = ['.vg-menu-list button', '.vg-menu-list .vg-btn', '.vg-menu-list [data-action]',
                   '.vg-menu-list .vg-menu-item', '.vg-overlay button'];
  var menuButtons = [];
  for(var i = 0; i < menuCands.length; i++){
    var list = Array.prototype.slice.call(document.querySelectorAll(menuCands[i]));
    if(list.length){ out.menuSelector = menuCands[i]; menuButtons = list; break; }
  }
  menuButtons.forEach(function(b, idx){ out.targets.push(describe(b, 'menu', idx)); });
  if(!menuButtons.length) out.missing.push('menu');

  // ---- 复原 ----
  snapshot.forEach(function(s){
    try{
      if(s.t === 'var'){
        if(s.value === '') s.el.style.removeProperty(s.prop);
        else s.el.style.setProperty(s.prop, s.value);
      } else {
        s.el.style.transform = s.value;
      }
    }catch(e){ out.restoreErrors.push({error: String(e)}); }
  });
  snapshot.forEach(function(s){
    var now = s.t === 'var' ? s.el.style.getPropertyValue(s.prop) : s.el.style.transform;
    if(now !== s.value) out.restoreErrors.push({prop: s.prop, expected: s.value, actual: now});
  });

  return out;
})()
"""


def _measure(rt, scale):
    literal = "null" if scale is None else repr(float(scale))
    return rt.eval(PROBE_JS.replace("__SCALE__", literal))


def _check_scale(chk, res, name, required_kinds):
    targets = res.get("targets") or []
    by_kind = {}
    for t in targets:
        by_kind.setdefault(t.get("kind"), []).append(t)
    missing = res.get("missing") or []

    for kind in required_kinds:
        chk.check(bool(by_kind.get(kind)),
                  "[%s] %s 元素存在（missing=%s）" % (name, KIND_LABEL.get(kind, kind), missing),
                  {"missing": missing})

    errs = res.get("restoreErrors") or []
    chk.check(not errs,
              "[%s] 覆写后精确复原（保存 %s 项）" % (name, res.get("savedCount")),
              errs)

    for kind, items in by_kind.items():
        # Only the kinds this state is about: the title menu covers the
        # dash button, so the dash belongs to the combat state alone.
        if kind not in required_kinds:
            continue
        spec = DRAW_SPEC.get(kind)
        if spec is None:
            continue
        label = KIND_LABEL.get(kind, kind)
        for t in items:
            if not t.get("visible"):
                chk.note("[%s] %s #%s 不可见，跳过该尺度下的判定" % (name, label, t.get("selector")))
                continue
            css_size = t.get("cssSize") or {}
            h_cands = [t["logical"]["h"], css_size.get("h", 0)]
            w_cands = [t["logical"]["w"], css_size.get("w", 0)]
            h_ok = any(h and abs(h - spec["h"]) <= spec["tol"] for h in h_cands)
            w_ok = any(w and abs(w - spec["w"]) <= spec["w_tol"] for w in w_cands)
            chk.check(h_ok,
                      "[%s] %s 绘制盒高 %s 逻辑px（期望 %s，候选 %s）"
                      % (name, label, t["logical"]["h"], spec["h"], h_cands),
                      t)
            chk.check(w_ok,
                      "[%s] %s 绘制盒宽 %s 逻辑px（期望 %s，候选 %s）"
                      % (name, label, t["logical"]["w"], spec["w"], w_cands),
                      t)

            hit = t.get("hit")
            if not hit:
                chk.check(False, "[%s] %s 未找到命中区扩展层" % (name, label), t)
                continue
            hs = hit["screen"]
            if kind == "menu":
                size = hs["h"]
                ok = size >= HIT_MIN[kind]
                detail = "命中区高 %.1f 屏幕px（下限 %s）" % (size, HIT_MIN[kind])
            else:
                size = min(hs["w"], hs["h"])
                ok = size >= HIT_MIN[kind]
                detail = "命中区直径 %.1f 屏幕px（下限 %s）" % (size, HIT_MIN[kind])
            chk.check(ok, "[%s] %s %s" % (name, label, detail), hit)

            pe = (hit.get("style") or {}).get("pointerEvents")
            chk.check(pe != "none",
                      "[%s] %s 命中区可接收指针事件（pointer-events=%s）" % (name, label, pe),
                      hit)

            for point in (hit.get("points") or []):
                chk.check(point.get("own") and not point.get("other"),
                          "[%s] %s 命中区 %s 点归属本按钮（hit=%s, other=%s）"
                          % (name, label, point.get("label"), point.get("hit"), point.get("other")),
                          point)


def main():
    chk = Checker("touch_scale")
    try:
        rt = rev2compat.Runtime("mobile_verify")
    except rev2compat.RuntimeUnavailable as exc:
        chk.check(False, "runtime backend 不可用：%s" % exc)
        return chk.finish()

    rt.reset()
    rt.wait(0.2)
    results = {}

    for name, scale in SCALES:
        # The overlay buttons only exist on the title screen, so the page
        # is reloaded for every scale: the menu is then measured in the
        # state it really appears in (before the run starts).
        rt.reset()
        rt.wait(0.2)
        res = _measure(rt, scale)
        results[name + ":menu"] = res
        _check_scale(chk, res, name + "/menu", ("menu",))

        if not rt.start_combat():
            chk.check(False, "[%s] 无法进入战斗态，HUD / 触摸控件不可见" % name)
            continue
        rt.advance(2)
        res2 = _measure(rt, scale)
        results[name + ":combat"] = res2
        _check_scale(chk, res2, name + "/combat", ("dash", "hud_pause"))

    rt.dump("touch_scale_hits", results)
    return chk.finish()


if __name__ == "__main__":
    sys.exit(main())
