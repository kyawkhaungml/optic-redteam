"""Render the walkthrough page to an MP4, frame by frame, so the result is deterministic.

    .venv/bin/python demo/record.py                    # 1920x1080, 30 fps, full length
    .venv/bin/python demo/record.py --fps 10 --scale 0.5 --start 40 --end 70   # quick preview

Requires: `pip install playwright && playwright install chromium` (once) and ffmpeg on PATH.
"""

from __future__ import annotations

import argparse
import functools
import http.server
import shutil
import subprocess
import sys
import threading
from pathlib import Path

DEMO = Path(__file__).resolve().parent
WIDTH, HEIGHT = 1920, 1080


def serve(directory: Path) -> tuple[http.server.ThreadingHTTPServer, int]:
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    handler.log_message = lambda *a, **k: None  # type: ignore[attr-defined]
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--scale", type=float, default=1.0, help="0.5 renders 960x540")
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--end", type=float, default=None, help="default: the page's __duration")
    ap.add_argument("--out", type=Path, default=DEMO / "out" / "optic_redteam_demo.mp4")
    ap.add_argument("--keep-frames", action="store_true")
    args = ap.parse_args()

    if shutil.which("ffmpeg") is None:
        sys.exit("ffmpeg not found on PATH (brew install ffmpeg)")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        sys.exit("playwright missing: .venv/bin/pip install playwright && .venv/bin/playwright install chromium")

    frames_dir = DEMO / "out" / "frames"
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    frames_dir.mkdir(parents=True)

    srv, port = serve(DEMO)
    w, h = int(WIDTH * args.scale), int(HEIGHT * args.scale)
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader",
                                               "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
            page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
            page.on("console", lambda m: print("  [page]", m.text) if m.type in ("error", "warning") else None)
            page.goto(f"http://127.0.0.1:{port}/index.html?record=1")
            page.wait_for_function("window.__ready === true", timeout=120_000)
            duration = page.evaluate("window.__duration")
            end = args.end if args.end is not None else duration
            n = int(round((end - args.start) * args.fps))
            print(f"rendering {n} frames at {args.fps} fps, {w}x{h}, t={args.start:.1f}..{end:.1f}s")
            for i in range(n):
                t = args.start + i / args.fps
                page.evaluate(f"window.__seek({t})")
                page.screenshot(path=str(frames_dir / f"{i:05d}.png"))
                if i % (args.fps * 5) == 0:
                    print(f"  t={t:6.1f}s  {i}/{n}")
            browser.close()
    finally:
        srv.shutdown()

    args.out.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-v", "error", "-framerate", str(args.fps), "-i", str(frames_dir / "%05d.png"),
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-movflags", "+faststart", str(args.out)]
    subprocess.run(cmd, check=True)
    if not args.keep_frames:
        shutil.rmtree(frames_dir)
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
