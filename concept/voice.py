"""Narration for the concept video. Generates one clip per scene with macOS `say`, measures each,
and writes assets/timeline.json (scene start/end) plus out/voice.wav aligned to that timeline.

    .venv/bin/python concept/voice.py [--voice Samantha] [--rate 178]
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"
OUT = HERE / "out"
VO = OUT / "vo"

# (scene id, minimum visual seconds, narration). Scene length = max(min_visual, speech + pad).
SCENES: list[tuple[str, float, str]] = [
    ("logo", 5.0,
     "This is Optic. A trust check for every document before it reaches your A.I."),
    ("problem", 11.0,
     "Teams feed PDFs and scans into language models and vector databases every day. "
     "But a machine does not read a page the way a person does. "
     "Small, human-readable changes can make OCR drop a part number or a quantity, and nobody notices."),
    ("scan", 26.0,
     "Drop a document in. Optic renders the page, runs two readers, extracts confidence and "
     "disagreement features, and scores it. "
     "Here is a maintenance order with one faded line. To a person, the page looks fine. "
     "The machine read the part number as a dash, and the quantity as punctuation. "
     "Optic flags the file for review and shows exactly which fields it could not trust."),
    ("integrate", 16.0,
     "Optic fits where documents already flow. Drop files into an S3 bucket, and every object comes back tagged. "
     "Add one line to your ingestion code. "
     "Or turn on the browser extension, and uploads to any chat assistant are checked first."),
    ("arch", 20.0,
     "Under the hood, requests enter through API Gateway. A Lambda container runs Tesseract and the detector. "
     "Verdicts land in DynamoDB, files in S3. "
     "The model is a gradient boosted classifier, trained on the red team sweep: "
     "two thousand four hundred attacked pages with known ground truth. "
     "Everything deploys from one C.D.K. stack."),
    ("close", 6.0,
     "Optic. Know what your A.I. is actually reading."),
]
PAD = 1.1      # silence after speech before the next scene
LEAD = 0.6     # silence before speech in each scene


def duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", str(path)], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", default="Samantha")
    ap.add_argument("--rate", type=int, default=178)
    args = ap.parse_args()
    VO.mkdir(parents=True, exist_ok=True)
    ASSETS.mkdir(exist_ok=True)

    timeline = []
    t = 0.0
    clips = []
    for sid, min_visual, text in SCENES:
        aiff = VO / f"{sid}.aiff"
        wav = VO / f"{sid}.wav"
        subprocess.run(["say", "-v", args.voice, "-r", str(args.rate), "-o", str(aiff), text], check=True)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(aiff), "-ar", "48000", "-ac", "2", str(wav)], check=True)
        d = duration(wav)
        length = max(min_visual, LEAD + d + PAD)
        timeline.append({"id": sid, "start": round(t, 3), "end": round(t + length, 3), "speech": round(d, 3), "text": text})
        clips.append((wav, t + LEAD))
        print(f"{sid:10s} speech {d:5.1f}s  scene {length:5.1f}s  starts {t:6.1f}s")
        t += length

    (ASSETS / "timeline.json").write_text(json.dumps({"duration": round(t, 3), "scenes": timeline}, indent=1))
    # mix all clips at their start offsets onto one track of the full length
    inputs: list[str] = []
    filters: list[str] = []
    for i, (wav, start) in enumerate(clips):
        inputs += ["-i", str(wav)]
        filters.append(f"[{i}]adelay={int(start * 1000)}|{int(start * 1000)}[a{i}]")
    mix = "".join(f"[a{i}]" for i in range(len(clips))) + f"amix=inputs={len(clips)}:normalize=0,apad=whole_dur={t:.3f}[out]"
    subprocess.run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(filters) + ";" + mix,
                    "-map", "[out]", "-ar", "48000", "-t", f"{t:.3f}", str(OUT / "voice.wav")], check=True)
    print(f"total {t:.1f}s -> {OUT / 'voice.wav'}")
    (HERE / "SCRIPT.md").write_text(
        "# Optic concept trailer: narration\n\n"
        + "\n".join(f"**{s['id']}** ({s['start']:.0f}s to {s['end']:.0f}s)  \n{s['text']}\n" for s in timeline),
        encoding="utf-8")


if __name__ == "__main__":
    main()
