#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["playwright==1.66.1"]
# ///
"""Compare chart redraws against a Git revision: --baseline-ref HEAD."""

import argparse
import json
import statistics
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "skills/presentation/lib"))
import server  # noqa: E402

SCENE = """```scene Chart
{charts:[{title:"Load",x:[0,10],series:{Curve:(x,s)=>{
  window.samples=(window.samples||0)+1;return Math.sin(x)*Math.cos(x)
}}}]}
```"""
MEASURE = """() => {
  const plot = document.querySelector('.scene-plot');
  for (let i=0;i<5;i++) plot.dispatchEvent(new PointerEvent('pointermove',{clientX:100}));
  window.samples=0; const start=performance.now();
  for (let i=0;i<30;i++) plot.dispatchEvent(new PointerEvent('pointermove',{clientX:100}));
  return {ms:performance.now()-start, samples:window.samples, width:plot.clientWidth};
}"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-ref", required=True, help="Git revision to compare with the working tree")
    args = parser.parse_args()
    baseline = subprocess.check_output(
        ["git", "--no-pager", "show", f"{args.baseline_ref}:skills/presentation/assets/scene.js"],
        cwd=ROOT, text=True,
    )
    with tempfile.TemporaryDirectory() as tmp:
        doc = Path(tmp) / "page.md"
        doc.write_text("# Six charts\n\n" + "\n\n".join([SCENE] * 6))
        srv = server.serve(doc, Path(tmp) / "threads.json", "benchmark")
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as runtime:
                browser = runtime.chromium.launch()
                for label, script in (("baseline", baseline), ("working_tree", None)):
                    context = browser.new_context(viewport={"width": 450, "height": 900})
                    if script is not None:
                        context.route("**/scene.js", lambda route: route.fulfill(
                            status=200, content_type="text/javascript", body=script))
                    page = context.new_page()
                    page.goto(f"{srv.origin}/#t=benchmark")
                    page.locator(".u-widget iframe").last.wait_for()
                    frames = [element.content_frame() for element in page.query_selector_all(".u-widget iframe")]
                    results = []
                    for frame in frames:
                        frame.wait_for_selector(".scene-plot")
                        frame.evaluate("""() => {
                          const b = document.querySelector('.scene-transport button');
                          if (b.textContent === 'Pause') b.click();
                        }""")
                        results.append(frame.evaluate(MEASURE))
                    print(json.dumps({"version": label, "scenes": len(results), "width": results[0]["width"],
                                      "samples_per_redraw": results[0]["samples"] // 30,
                                      "median_ms_per_30_redraws": round(statistics.median(r["ms"] for r in results), 2)}))
                    context.close()
                browser.close()
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    main()
