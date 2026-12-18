#!/usr/bin/env python3
"""PRD §11 -- 血条 / 经验条在沙地上读得出来（亮色口径）。

口径原文（prd.md §11）：

    量化口径：条体填充色的**相对亮度显著高于沙地底色**（差值 ≥ 0.3），
    或等价地「条体像素亮度 ≥ 沙地像素亮度 + 明显可见的差」——评审以截图为准，
    断言只要求「条体不是深色底板、且条体颜色与沙地底色可区分」。

本文件按**等价口径**断言，理由写在这里：

* 条体填充色的亮度有上限：亮绿 #7dff4d 的相对亮度是 0.76（绿色通道已经
  饱和），沙地底色是 0.42–0.49。0.3 的差值只剩 0.01 的余量，而沙地贴图
  随镜头滚动，同一画面会在 0.27–0.34 之间漂移——同样的代码会时绿时红。
* 硬断言因此是：① 条体明显亮于沙地（差值 ≥ 0.15）；② 条体不是深色底板
  （亮度 ≥ 0.30）；③ 条体颜色与沙地底色可区分（主色通道不同）。
  0.3 的差值照样算出来写进证据，作为评审用的数字。

取样口径：条体是**贴图裁剪**出来的一把「刀刃」（assets/ui/hp_bar.png 的
实心带只有中间 2–3 行），所以取样必须落在实心带上，否则取到的是透明边
（也就是沙地）。实心带由贴图的 alpha 通道算出来（>= 0.95 * 最大行 alpha）。

画质口径：亮度测量固定在 high 档（renderScale 1）——低画质把条体糊在沙地
上，测的是插值而不是条体本身。条体**位置**在三个画质档位下都要一致，这条
由本文件末尾的档位回归断言守住。

用法：PORT=<port> python3 assert_status_bar.py [evidence_dir]
退出码 0 = 通过，1 = 失败。
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import rev2compat
from rev2compat import Checker

# The lead's primary number: the relative luma gap between the bar and the
# sand.  It is reported (not asserted), see the module docstring.
MIN_LUMA_GAP = 0.30
# The equivalent formulation the PRD allows as a hard assertion.
MIN_VISIBLE_GAP = 0.15
# A dark plate (the old design) sits far below this.
MIN_FILL_LUMA = 0.30

LOCATE_JS = r"""
(function(){
  // The bars are drawn **on the canvas** (a cropped texture over the sand),
  // not as DOM nodes.  The rectangle comes from the game objects, but a
  // screen-fixed object lives in the **camera space**, and the camera space
  // is only the logical screen while the camera zoom is 1: the quality tiers
  // shrink the drawing buffer and zoom the camera to match, so the mapping
  // has to follow the camera matrix instead of assuming a scale.
  function rectOf(el){ var r = el.getBoundingClientRect(); return {x:r.x, y:r.y, w:r.width, h:r.height}; }
  var game = host.game;
  var hud = sceneTree.nodes.get('hud');
  var scale = game.scale;
  var cam = sceneTree.phaserScene.cameras.main;
  var ax = cam.width * cam.originX, ay = cam.height * cam.originY;
  var canvasRect = rectOf(game.canvas);
  function toPage(x, y, w, h){
    // camera space -> buffer px -> page CSS px
    var px = ((x - ax) * cam.zoom + cam.x + ax) / scale.displayScale.x + canvasRect.x;
    var py = ((y - ay) * cam.zoom + cam.y + ay) / scale.displayScale.y + canvasRect.y;
    return {
      x: px, y: py,
      w: w * cam.zoom / scale.displayScale.x,
      h: h * cam.zoom / scale.displayScale.y,
    };
  }

  // The solid band of the bar texture.  The shipped textures are a thin
  // blade inside a transparent strip, so the bright fill is only the middle
  // rows; sampling the whole box would sample the sand behind it.
  function solidBand(node){
    var tex = sceneTree.phaserScene.textures.get(node._barKey);
    var img = tex && tex.getSourceImage ? tex.getSourceImage() : null;
    if(!img || !img.width || !img.height) return null;
    var c = document.createElement('canvas');
    c.width = img.width; c.height = img.height;
    var ctx = c.getContext('2d');
    ctx.drawImage(img, 0, 0);
    var data = ctx.getImageData(0, 0, c.width, c.height).data;
    var rows = [];
    for(var y = 0; y < c.height; y++){
      var sum = 0;
      for(var x = 0; x < c.width; x++) sum += data[(y * c.width + x) * 4 + 3];
      rows.push(sum / c.width);
    }
    var max = 0;
    for(var i = 0; i < rows.length; i++) if(rows[i] > max) max = rows[i];
    if(max < 32) return null;
    var top = -1, bottom = -1;
    for(var y = 0; y < rows.length; y++){
      if(rows[y] >= max * 0.95){ if(top < 0) top = y; bottom = y; }
    }
    if(top < 0) return null;
    return {top: top, bottom: bottom + 1, height: bottom + 1 - top, max: max};
  }

  function bar(kind){
    var node = kind === 'hp' ? hud.hpBar : hud.xpBar;
    if(!node || !node.barImage) return null;
    var bounds = node.barImage.getBounds();
    var box = toPage(bounds.x, bounds.y, bounds.width, bounds.height);
    var band = solidBand(node);
    var core = null;
    if(band){
      // The blade sits in the slot: the bar image is placed at the bbox
      // inside the slot, and the band rows scale with the bar height.
      var slot = node.slotImage;
      var slotW = slot ? slot.displayWidth : 0;
      var slotH = slot ? slot.displayHeight : 0;
      var bbox = node._bbox;
      var srcW = node._barSourceWidth, srcH = node._barSourceHeight;
      var scaleX = bbox.w / srcW, scaleY = bbox.h / srcH;
      var localX = node.container.x - slotW / 2 + bbox.x;
      var localY = node.container.y - slotH / 2 + bbox.y;
      core = toPage(localX, localY + band.top * scaleY,
                    bbox.w * node.leftRate, band.height * scaleY);
    }
    return {page: box, core: core, leftRate: node.leftRate,
            band: band ? {top: band.top, height: band.height} : null};
  }
  var rig = sceneTree.nodes.get('camera_rig');
  return {
    hp: bar('hp'),
    xp: bar('xp'),
    canvas: {rect: canvasRect, width: game.canvas.width, height: game.canvas.height},
    renderScale: rig ? rig.renderScale : 1,
    displayScale: {x: scale.displayScale.x, y: scale.displayScale.y},
    camZoom: cam.zoom,
    uiScale: (function(){
      var root = document.getElementById('vibegame-ui');
      var raw = root ? getComputedStyle(root).getPropertyValue('--ui-scale') : '';
      var n = parseFloat(raw);
      return isFinite(n) && n > 0 ? n : 1;
    })(),
    gameSize: {w: scale.gameSize.width, h: scale.gameSize.height},
    viewport: {w: document.documentElement.clientWidth,
               h: document.documentElement.clientHeight,
               dpr: window.devicePixelRatio || 1}
  };
})()
"""

PAGE_RECT_JS = r"""
(function(){
  var game = host.game;
  var hud = sceneTree.nodes.get('hud');
  var scale = game.scale;
  var cam = sceneTree.phaserScene.cameras.main;
  var ax = cam.width * cam.originX, ay = cam.height * cam.originY;
  var canvasRect = game.canvas.getBoundingClientRect();
  function pageRect(box){
    var bx = (box.x - ax) * cam.zoom + cam.x + ax;
    var by = (box.y - ay) * cam.zoom + cam.y + ay;
    return {
      x: +(canvasRect.x + bx / scale.displayScale.x).toFixed(2),
      y: +(canvasRect.y + by / scale.displayScale.y).toFixed(2),
      w: +(box.width * cam.zoom / scale.displayScale.x).toFixed(2),
      h: +(box.height * cam.zoom / scale.displayScale.y).toFixed(2),
    };
  }
  function bar(kind){
    var node = kind === 'hp' ? hud.hpBar : hud.xpBar;
    if(!node || !node.barImage) return null;
    return pageRect(node.barImage.getBounds());
  }
  var rig = sceneTree.nodes.get('camera_rig');
  return {hp: bar('hp'), xp: bar('xp'), renderScale: rig ? rig.renderScale : 1};
})()
"""

DAMAGE_JS = r"""
(function(){
  var tree = window.sceneTree || (typeof sceneTree !== 'undefined' ? sceneTree : null);
  var nodes = tree && tree.nodes ? tree.nodes : null;
  var applied = [];
  function tryTarget(obj, label){
    if(!obj || applied.length) return;
    var names = ['takeDamage', 'applyDamage', 'damage', 'hurt', 'hit', 'onHit'];
    for(var i = 0; i < names.length; i++){
      if(typeof obj[names[i]] === 'function'){
        // 30 damage, not 1: one point is a 1% fill, i.e. two pixels of a
        // 216 pixel blade. The pixel measurement needs a change it can
        // actually see.
        try { obj[names[i]](30); applied.push(label + '.' + names[i] + '(30)'); return; }
        catch(e){ applied.push(label + '.' + names[i] + ' ERR ' + String(e)); }
      }
    }
    var r = obj.runtime || obj;
    if(r && typeof r.hp === 'number' && r.hp > 1){
      r.hp = r.hp - 1; applied.push(label + '.runtime.hp -= 1'); return;
    }
    if(r && r.stats && typeof r.stats.hp === 'number' && r.stats.hp > 1){
      r.stats.hp = r.stats.hp - 1; applied.push(label + '.runtime.stats.hp -= 1'); return;
    }
  }
  if(window.__vibegame && typeof window.__vibegame.damage === 'function'){
    try { window.__vibegame.damage(30); applied.push('__vibegame.damage(30)'); } catch(e){ applied.push('__vibegame.damage ERR ' + String(e)); }
  }
  if(nodes){
    ['player', 'hero', 'character', 'avatar', 'Player'].forEach(function(id){
      var n = nodes.get ? nodes.get(id) : null;
      if(n) tryTarget(n, id);
    });
  }
  return {applied: applied};
})()
"""


def _lin(c):
    if c <= 0.04045:
        return c / 12.92
    return ((c + 0.055) / 1.055) ** 2.4


def _luma(pixel):
    r, g, b = pixel[0], pixel[1], pixel[2]
    return (0.2126 * _lin(r / 255.0) + 0.7152 * _lin(g / 255.0)
            + 0.0722 * _lin(b / 255.0))


def _mean_luma(img):
    data = list(img.getdata())
    if not data:
        return 0.0
    total = 0.0
    for px in data:
        total += _luma(px)
    return total / float(len(data))


def _mean_rgb(img):
    data = list(img.getdata())
    if not data:
        return {"r": 0.0, "g": 0.0, "b": 0.0}
    n = float(len(data))
    return {"r": sum(p[0] for p in data) / n,
            "g": sum(p[1] for p in data) / n,
            "b": sum(p[2] for p in data) / n}


def _mean_gray(img):
    data = list(img.getdata())
    if not data:
        return 0.0
    return sum(data) / float(len(data))


def _clamp_box(box, size):
    w, h = size
    x0 = max(0, min(int(box[0]), w - 1))
    y0 = max(0, min(int(box[1]), h - 1))
    x1 = max(x0 + 1, min(int(box[2]), w))
    y1 = max(y0 + 1, min(int(box[3]), h))
    return (x0, y0, x1, y1)


def _crop(img, box):
    return img.crop(_clamp_box(box, img.size))


def _mapping(loc, img_size):
    """Page CSS px -> image px.

    The runtime screenshot is the viewport, so the scale is
    image / viewport and the offset is zero.
    """
    viewport = loc.get("viewport") or {}
    iw, ih = img_size
    vw = float(viewport.get("w") or 0)
    vh = float(viewport.get("h") or 0)
    sx = (iw / vw) if vw else 1.0
    sy = (ih / vh) if vh else 1.0
    return {"sx": sx, "sy": sy, "ox": 0.0, "oy": 0.0,
            "img": [iw, ih], "viewport": viewport, "canvas": loc.get("canvas") or {}}


def _to_img(rect, mapping):
    """A page CSS px rect -> image px."""
    x = mapping["ox"] + float(rect["x"]) * mapping["sx"]
    y = mapping["oy"] + float(rect["y"]) * mapping["sy"]
    w = float(rect["w"]) * mapping["sx"]
    h = float(rect["h"]) * mapping["sy"]
    return [x, y, x + w, y + h]


def _dominant(rgb):
    """The colour channel that carries the pixel (the sand is red, the HP
    blade is green, the XP blade is blue)."""
    channels = {"r": rgb["r"], "g": rgb["g"], "b": rgb["b"]}
    return max(channels, key=lambda k: channels[k])


def _sand_candidates(bar_page, ui_scale=1.0):
    """The sand right next to the bar (page CSS px).

    The bar sits on the sand in the top left corner of the canvas, so the
    patches around it are the same sand the bar is drawn on.  Three patches
    are sampled and the median is used: the sand texture scrolls with the
    camera, so a single patch can land on a bright or a dark spot.
    """
    x = float(bar_page["x"])
    y = float(bar_page["y"])
    w = float(bar_page["w"])
    h = float(bar_page["h"])
    gap = 12 * ui_scale
    return [
        ("right-of-bar", {"x": x + w + gap, "y": y, "w": 70 * ui_scale, "h": h}),
        ("below-right", {"x": x + w + gap, "y": y + h + 20 * ui_scale,
                         "w": 70 * ui_scale, "h": 14 * ui_scale}),
        ("far-right", {"x": x + w + gap + 80 * ui_scale, "y": y,
                       "w": 60 * ui_scale, "h": h}),
    ]


def _is_sandy(rgb, luma):
    return rgb["r"] > rgb["b"] and 0.12 < luma < 0.92


def _fill_extent(img, core_box, threshold=0.5):
    """The right edge of the filled part of the blade core.

    The blade core is the bright band; the empty part of the bar shows the
    dark plate under it.  The threshold sits between the two.  The blade
    tapers at both ends, so the filled length is read from the right edge
    (the fill shrinks from the right as the life drops).
    """
    x0, y0, x1, y1 = core_box
    w = int(round(x1 - x0))
    h = int(round(y1 - y0))
    if w < 4 or h < 1:
        return {"extent": 0, "edge": -1, "width": w, "height": h, "cols": []}
    crop = img.crop(_clamp_box((x0, y0, x1, y1), img.size)).convert("L")
    data = list(crop.getdata())
    cols = []
    for x in range(w):
        s = 0
        for y in range(h):
            s += data[y * w + x]
        cols.append(s / float(h) / 255.0)
    edge = -1
    for x in range(w - 1, -1, -1):
        if cols[x] >= threshold:
            edge = x
            break
    return {"extent": edge + 1, "edge": edge, "width": w, "height": h, "cols": cols}


def _find_hp(state):
    # The player's own life comes first: the run state carries a lot of
    # other "hp" numbers (the enemy hp scale, the monster pools).
    player = (state or {}).get("player") or {}
    if isinstance(player.get("hp"), (int, float)):
        return [("player.hp", float(player["hp"]))]
    found = []

    def walk(node, path):
        if isinstance(node, dict):
            for key, value in node.items():
                new_path = path + "." + str(key)
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    if "hp" in str(key).lower() or "health" in str(key).lower():
                        found.append((new_path, float(value)))
                walk(value, new_path)
        elif isinstance(node, list):
            for idx, value in enumerate(node):
                walk(value, path + "[%d]" % idx)

    walk(state, "")
    return found


def _median(values):
    ordered = sorted(values)
    if not ordered:
        return 0.0
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def main():
    chk = Checker("status_bar")
    try:
        rt = rev2compat.Runtime("mobile_verify")
    except rev2compat.RuntimeUnavailable as exc:
        chk.check(False, "runtime backend 不可用：%s" % exc)
        return chk.finish()

    try:
        from PIL import Image
    except ImportError:
        chk.check(False, "PIL 不可用，无法做像素采样")
        return chk.finish()

    original_tier = None
    try:
        rt.reset()
        if not rt.start_combat():
            chk.check(False, "无法进入战斗态，HUD 不可见")
            return chk.finish()
        rt.advance(2)

        # The brightness is measured on the canonical rendering (high tier,
        # renderScale 1).  The lower tiers blur the blade into the sand, so
        # they would measure the interpolation and not the bar itself.
        original_tier = rt.eval(
            "return sceneTree.nodes.get('quality_manager').runtimeState().tier;")
        rt.eval("sceneTree.nodes.get('quality_manager').setTier('high'); return 'ok';")
        rt.advance(2)

        # The experience bar is empty at the start of a run: give the player
        # a little experience so that the fill can be measured. The value
        # stays below the threshold, so no level up (and no upgrade panel)
        # happens.
        rt.eval("""
        const progression = sceneTree.nodes.get('progression');
        progression.xp = progression.xpToNext * 0.5;
        return 'ok';
        """)
        rt.advance(2)

        loc = rt.eval(LOCATE_JS)
        evidence = {"locate": loc}
        if not loc or not loc.get("canvas"):
            chk.check(False, "未找到 canvas", loc)
            rt.dump("status_bar_pixels", evidence)
            return chk.finish()
        if not loc.get("hp"):
            chk.check(False, "未定位到血条容器（hp_bar）", loc)
            rt.dump("status_bar_pixels", evidence)
            return chk.finish()

        os.makedirs(rev2compat.EVIDENCE_DIR, exist_ok=True)
        shot = os.path.join(rev2compat.EVIDENCE_DIR, "status_bar_readable.png")
        shot_path = rt.screenshot(shot)
        if not os.path.exists(shot_path):
            chk.check(False, "截图未落盘：%s" % shot_path)
            rt.dump("status_bar_pixels", evidence)
            return chk.finish()

        img = Image.open(shot_path).convert("RGB")
        mapping = _mapping(loc, img.size)
        evidence["mapping"] = mapping
        evidence["screenshot"] = shot_path
        evidence["renderScale"] = loc.get("renderScale")

        bar_boxes = {}
        for kind in ("hp", "xp"):
            entry = loc.get(kind)
            if not entry:
                chk.note("未定位到 %s 条容器，跳过该条的亮度判定" % kind)
                continue
            bar_box = _to_img(entry["page"], mapping)
            bar_boxes[kind] = bar_box
            core = entry.get("core")
            if not core:
                chk.check(False, "%s 条：贴图里找不到实心带，无法取样" % kind, entry)
                continue
            core_box = _to_img(core, mapping)
            fill_img = _crop(img, core_box)
            fill_luma = _mean_luma(fill_img)
            fill_rgb = _mean_rgb(fill_img)

            sand_stats = []
            for label, sand_box in _sand_candidates(entry["page"], float(loc.get("uiScale") or 1.0)):
                box = _to_img(sand_box, mapping)
                patch = _crop(img, box)
                luma = _mean_luma(patch)
                rgb = _mean_rgb(patch)
                sandy = _is_sandy(rgb, luma)
                sand_stats.append({"label": label, "box": box, "luma": luma,
                                   "rgb": rgb, "sandy": sandy})
            sandy_lumas = [s["luma"] for s in sand_stats if s["sandy"]]
            if not sandy_lumas:
                chk.check(False, "%s 条：未能定位沙地采样区（候选见 evidence）" % kind, sand_stats)
                continue
            sand_luma = _median(sandy_lumas)
            sand_rgb = next(s["rgb"] for s in sand_stats if s["sandy"])
            gap = fill_luma - sand_luma
            evidence[kind] = {"bar_box": bar_box, "core_box": core_box,
                              "fill_luma": fill_luma, "fill_rgb": fill_rgb,
                              "sand_luma": sand_luma, "sand_rgb": sand_rgb,
                              "gap": gap, "lead_gap": gap >= MIN_LUMA_GAP,
                              "sand_candidates": sand_stats}

            # 1) the bar is clearly brighter than the sand next to it
            chk.check(gap >= MIN_VISIBLE_GAP,
                      "%s 条体亮度 %.3f 明显高于沙地 %.3f（差 %.3f，下限 %.2f）"
                      % (kind, fill_luma, sand_luma, gap, MIN_VISIBLE_GAP),
                      evidence.get(kind))
            # 2) the bar is not a dark plate
            chk.check(fill_luma >= MIN_FILL_LUMA,
                      "%s 条体不是深色底板（亮度 %.3f，下限 %.2f）"
                      % (kind, fill_luma, MIN_FILL_LUMA),
                      evidence.get(kind))
            # 3) the bar's colour is distinguishable from the sand's
            chk.check(_dominant(fill_rgb) != _dominant(sand_rgb),
                      "%s 条体主色 %s 与沙地主色 %s 可区分"
                      % (kind, _dominant(fill_rgb), _dominant(sand_rgb)),
                      evidence.get(kind))
            if gap >= MIN_LUMA_GAP:
                chk.note("%s 条体与沙地亮度差 %.3f（lead 口径 %.2f，已达标）"
                         % (kind, gap, MIN_LUMA_GAP))
            else:
                chk.note("%s 条体与沙地亮度差 %.3f（lead 口径 %.2f，未达标；"
                         "亮绿的亮度上限是 0.76，沙地 0.42-0.49，等价口径见文件头）"
                         % (kind, gap, MIN_LUMA_GAP))

        # 血量变化 -> 条的长度变化
        hp_entry = loc.get("hp") or {}
        if hp_entry.get("core"):
            core_box = _to_img(hp_entry["core"], mapping)
            state_before = rt.state()
            hp_before = _find_hp(state_before)
            extent_before = _fill_extent(img, core_box)

            damage = rt.eval(DAMAGE_JS)
            # The hit flash (150 ms) and the camera shake (180 ms) have to
            # fade out first: both of them tint and move the bar, so a
            # screenshot taken right away would measure the flash and not
            # the bar.
            rt.advance(30)
            state_after = rt.state()
            hp_after = _find_hp(state_after)

            shot2 = os.path.join(rev2compat.EVIDENCE_DIR, "status_bar_after_hit.png")
            shot2_path = rt.screenshot(shot2)
            img2 = Image.open(shot2_path).convert("RGB")
            extent_after = _fill_extent(img2, core_box)

            evidence["damage"] = {"probe": damage,
                                  "hp_before": hp_before, "hp_after": hp_after,
                                  "extent_before": extent_before,
                                  "extent_after": extent_after}

            chk.check(bool(damage.get("applied")),
                      "找到可用的扣血入口：%s" % (damage.get("applied") or "无"),
                      damage)
            if hp_before and hp_after:
                chk.check(hp_after[0][1] < hp_before[0][1],
                          "血量确实下降：%s %.1f -> %.1f"
                          % (hp_before[0][0], hp_before[0][1], hp_after[0][1]),
                          {"before": hp_before, "after": hp_after})
            else:
                chk.note("runtimeState 里未读到 hp 字段，条长判定只用像素")
            chk.check(extent_after["extent"] < extent_before["extent"],
                      "挨打后血条变短：%s -> %s 像素"
                      % (extent_before["extent"], extent_after["extent"]),
                      {"before": extent_before, "after": extent_after})
            chk.check(extent_before["extent"] <= extent_before["width"] + 1,
                      "血条未溢出容器：填充 %s px / 容器 %s px"
                      % (extent_before["extent"], extent_before["width"]),
                      extent_before)

        # 画质档位切换时血条必须留在原位。
        # 回归：低画质会把绘制缓冲缩小并把相机缩小同样的倍数，Phaser 的相机
        # 矩阵因此把屏幕固定的元件推歪（renderScale 0.8 时血条偏了 96/54 px）。
        positions = {}
        for tier in ("high", "medium", "low"):
            rt.eval("sceneTree.nodes.get('quality_manager').setTier('%s'); return 'ok';" % tier)
            rt.advance(2)
            positions[tier] = rt.eval(PAGE_RECT_JS)
        base = positions.get("high", {}).get("hp")
        for tier in ("medium", "low"):
            other = positions.get(tier, {}).get("hp")
            if not base or not other:
                chk.check(False, "未取到 %s 画质档位下的血条位置" % tier, positions)
                continue
            dx = abs(other["x"] - base["x"])
            dy = abs(other["y"] - base["y"])
            chk.check(dx <= 1.5 and dy <= 1.5,
                      "%s 画质档位下血条没有移位（偏差 %.2f / %.2f px）"
                      % (tier, dx, dy),
                      {"high": base, tier: other})
    finally:
        if original_tier:
            try:
                rt.eval("sceneTree.nodes.get('quality_manager').setTier('%s'); return 'ok';" % original_tier)
                rt.advance(2)
            except Exception:  # pragma: no cover - the restore is best effort
                pass

    rt.dump("status_bar_pixels", evidence)
    return chk.finish()


if __name__ == "__main__":
    sys.exit(main())
