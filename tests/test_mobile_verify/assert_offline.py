"""Terminal State 4 + D8: the page does not need the internet.

A phone that cannot reach cdn.jsdelivr.net or fonts.googleapis.com used to
get a white page. Phaser and the pixel font are vendored locally now, so the
page must not ask any other host for anything.

The check has two sources, because the Resource Timing API is **not** usable
in the runtime harness: the fake clock replaces `performance.getEntries*`
with a no-op, so the entry list is always empty (the old implementation of
this file could therefore never pass).

1. **The network log of the browser** (the runtime records every request the
   page makes): no request may leave this origin, and the game really did
   load its assets, its configs and its audio.
2. **The subresources of the DOM** (the script / link / img elements, the
   `url()` references of the style sheets, the declared font faces): the
   initial page load is local, and the vendored Phaser build and the pixel
   font come from this project.

用法：PORT=<port> python3 assert_offline.py [evidence_dir]
退出码 0 = 通过，1 = 失败。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from urllib.parse import urlparse  # noqa: E402

from vgrt import check, close_to, fail  # noqa: E402
from mobilekit import Suite  # noqa: E402

EVIDENCE = sys.argv[1] if len(sys.argv) > 1 else "."
suite = Suite(EVIDENCE)
rt = suite.rt

SUBSOURCES_JS = r"""
(function(){
  const urls = [];
  const add = (url, kind) => { if(url) urls.push({url: String(url), kind}); };
  const absolute = (url, base) => {
    try { return new URL(url, base || location.href).href; } catch (e) { return String(url); }
  };
  document.querySelectorAll('script[src]').forEach((el) => add(el.src, 'script'));
  document.querySelectorAll('link[href]').forEach((el) => add(el.href, 'link'));
  document.querySelectorAll('img[src]').forEach((el) => add(el.src, 'img'));
  document.querySelectorAll('audio[src], video[src], source[src]').forEach((el) => add(el.src, 'media'));
  document.querySelectorAll('iframe[src]').forEach((el) => add(el.src, 'iframe'));
  // The style sheets: every url() (the pixel font lives in an @font-face).
  for (const sheet of Array.from(document.styleSheets)) {
    let rules = null;
    try { rules = sheet.cssRules; } catch (e) { rules = null; }
    if (!rules) continue;
    for (const rule of Array.from(rules)) {
      const text = rule.cssText || '';
      const re = /url\(\s*(['"]?)([^'")]+)\1\s*\)/g;
      let m = null;
      while ((m = re.exec(text))) {
        add(absolute(m[2], sheet.href || location.href), 'css');
      }
    }
  }
  // The font faces the page declared.
  const fonts = [];
  if (document.fonts && document.fonts.forEach) {
    document.fonts.forEach((face) => fonts.push({family: face.family, status: face.status}));
  }
  return {origin: location.origin, href: location.href, urls, fonts};
})()
"""


def _host_of(url):
    """The host of a URL; empty for a relative URL."""
    if url.startswith("//"):
        return urlparse("http:" + url).netloc
    if "://" in url:
        return urlparse(url).netloc
    return ""


def _is_local(url, origin):
    """A URL that stays on this machine.

    Relative URLs are local by definition (the page resolves them against
    its own origin); an absolute URL is local when its host is the host of
    the page.
    """
    if url.startswith("data:") or url.startswith("blob:"):
        return True
    host = _host_of(url)
    if not host:
        return True
    return host == urlparse(origin).netloc


print("== the page loads and plays without the internet ==")
suite.reset()
suite.start_combat()
state = suite.state()
check(state["sceneState"] == "combat",
      "the game reaches the fight (%s)" % state["sceneState"])

print("== the initial page load is local (D8) ==")
subsources = suite.dump("offline_subsources.json", suite.rt.eval(SUBSOURCES_JS))
origin = subsources["origin"]
outside = [item for item in subsources["urls"]
           if not _is_local(item["url"], origin)]
check(not outside, "every subresource of the page is local (%s)" % outside[:5])
check(len(subsources["urls"]) > 0,
      "the page really has subresources (%s)" % len(subsources["urls"]))

print("== no request leaves this machine (D8) ==")
network = suite.dump("offline_network.json", rt.network())
external = [entry for entry in network
            if entry.get("url") and not _is_local(entry["url"], origin)]
check(not external, "no request goes to another host (%s)" % external[:5])
check(len(network) > 0,
      "the page really loaded its resources (%s requests)" % len(network))
failed = [entry for entry in network if entry.get("ok") is False]
check(not failed, "no request failed (%s)" % failed[:5])

print("== Phaser and the pixel font come from this project (D8) ==")
names = [item["url"] for item in subsources["urls"]]
phaser = [name for name in names if "phaser" in name]
check(any("engine/vendor/phaser.min.js" in name for name in phaser),
      "the local Phaser build is loaded (%s)" % phaser)
fonts = [name for name in names if name.endswith(".woff2")]
check(any("engine/vendor/fonts/" in name for name in fonts),
      "the local pixel font is declared (%s)" % fonts)
families = [face["family"] for face in subsources["fonts"]]
check(any("Press Start" in family for family in families),
      "the pixel font face is registered (%s)" % families)

errors = rt.console_errors()
check(not errors, "the console has no errors (%s)" % errors)
print("OFFLINE_OK")
