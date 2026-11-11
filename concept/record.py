"""Record the concept trailer to MP4 with the narration track.

    .venv/bin/python concept/record.py                 # 1920x1080, 30 fps
    .venv/bin/python concept/record.py --fps 10 --scale 0.5 --start 20 --end 48   # quick preview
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

HERE = Path(__file__).resolve().parent
WIDTH, HEIGHT = 1920, 1080


def serve(directory: Path):
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    handler.log_message = lambda *a, **k: None  # type: ignore[attr-defined]
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--end", type=float, default=None)
    ap.add_argument("--out", type=Path, default=HERE / "out" / "optic_concept_trailer.mp4")
    ap.add_argument("--no-audio", action="store_true")
    args = ap.parse_args()
    from playwright.sync_api import sync_playwright

    frames = HERE / "out" / "frames"
    if frames.exists():
        shutil.rmtree(frames)
    frames.mkdir(parents=True)
    srv, port = serve(HERE)
    w, h = int(WIDTH * args.scale), int(HEIGHT * args.scale)
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=args.scale)
            page.on("console", lambda m: print("  [page]", m.text) if m.type in ("error", "warning") else None)
            page.on("pageerror", lambda e: print("  [pageerror]", e))
            page.goto(f"http://127.0.0.1:{port}/index.html?record=1")
            page.wait_for_function("window.__ready === true", timeout=60_000)
            duration = page.evaluate("window.__duration")
            end = args.end if args.end is not None else duration
            n = int(round((end - args.start) * args.fps))
            print(f"rendering {n} frames at {args.fps} fps, {w}x{h}, t={args.start:.1f}..{end:.1f}s")
            for i in range(n):
                t = args.start + i / args.fps
                page.evaluate(f"window.__seek({t})")
                page.screenshot(path=str(frames / f"{i:05d}.png"))
                if i % (args.fps * 10) == 0:
                    print(f"  t={t:6.1f}s  {i}/{n}")
            browser.close()
    finally:
        srv.shutdown()

    args.out.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-v", "error", "-framerate", str(args.fps), "-i", str(frames / "%05d.png")]
    voice = HERE / "out" / "voice.wav"
    if not args.no_audio and voice.exists():
        cmd += ["-ss", f"{args.start:.3f}", "-i", str(voice), "-c:a", "aac", "-b:a", "160k", "-shortest"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-movflags", "+faststart", str(args.out)]
    subprocess.run(cmd, check=True)
    shutil.rmtree(frames)
    print("wrote", args.out)


if __name__ == "__main__":
    main()
