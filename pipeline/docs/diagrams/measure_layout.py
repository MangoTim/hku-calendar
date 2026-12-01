"""Measure the rendered geometry of the design picture.

    python docs/diagrams/measure_layout.py

Reads docs/diagrams/diagram-design-draft.html, injects a probe that reports
the bounding box and the key computed style of every element that carries a
class, runs headless Chrome over it, and writes docs/diagrams/layout.json.

The numbers are what the PowerPoint builder places its shapes on, so the two
copies land in the same place instead of being eyeballed.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

PROBE = """
<script>
(function () {
  const out = [];
  const seen = new Set();
  const extra = [".legend span", ".legend i", ".gitbox i", ".db-head i",
                 ".hookh", ".conn", ".leftcol"];
  const all = Array.from(document.querySelectorAll("*"));
  for (const el of all) {
    const hasClass = el.className && typeof el.className === "string";
    const wanted = extra.some((s) => el.matches(s));
    if (!hasClass && !wanted) continue;
    if (["HTML", "HEAD", "BODY", "STYLE", "SCRIPT"].includes(el.tagName)) continue;
    const r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) continue;
    const key = el.tagName + "|" + el.className + "|" + Math.round(r.x) + "," +
                Math.round(r.y) + "," + Math.round(r.width);
    if (seen.has(key)) continue;
    seen.add(key);
    const s = getComputedStyle(el);
    out.push({
      tag: el.tagName.toLowerCase(),
      cls: el.className,
      text: (el.textContent || "").trim().slice(0, 90),
      x: Math.round(r.x * 10) / 10, y: Math.round(r.y * 10) / 10,
      w: Math.round(r.width * 10) / 10, h: Math.round(r.height * 10) / 10,
      fs: s.fontSize, fw: s.fontWeight, ff: s.fontFamily.slice(0, 30),
      color: s.color, bg: s.backgroundColor, ta: s.textAlign,
      bc: s.borderTopColor, bw: s.borderTopWidth, bs: s.borderTopStyle,
      br: s.borderRadius, ls: s.letterSpacing,
    });
  }
  const pre = document.createElement("pre");
  pre.id = "ppt-measure";
  pre.textContent = "<<<JSON>>>" + JSON.stringify(out) + "<<<END>>>";
  document.body.appendChild(pre);
})();
</script>
"""


def main() -> int:
    src = HERE / "diagram-design-draft.html"
    if not src.exists():
        raise SystemExit(f"{src} not found — run build_design_draft.py first")

    html = src.read_text(encoding="utf-8")
    html = html.replace("</body>", PROBE + "</body>")
    probe_path = HERE / "_probe.html"
    probe_path.write_text(html, encoding="utf-8")

    cmd = [CHROME, "--headless=new", "--disable-gpu", "--no-sandbox",
           "--window-size=1700,1000", "--dump-dom", probe_path.as_uri()]
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                            errors="replace")
    probe_path.unlink(missing_ok=True)

    match = re.search(r"&lt;&lt;&lt;JSON&gt;&gt;&gt;(.*?)&lt;&lt;&lt;END&gt;&gt;&gt;", result.stdout, re.S)
    if not match:
        match = re.search(r"<<<JSON>>>(.*?)<<<END>>>", result.stdout, re.S)
    if not match:
        print(result.stdout[:3000])
        raise SystemExit("the probe did not report back")

    data = json.loads(match.group(1))
    out = HERE / "layout.json"
    out.write_text(json.dumps(data, indent=1), encoding="utf-8")
    print(f"wrote {out}  ({len(data)} elements)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
