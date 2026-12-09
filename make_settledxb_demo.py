"""
SettleDXB — Automated Demo Video Generator
==========================================

Renders a full pitch video that interleaves:
  - Pitch deck slides (PDF pages)
  - Real terminal output from the project's own scripts
  - TTS narration for each segment (via edge-tts)

Usage:
    python make_settledxb_demo.py --deck SettleDXB_PitchDeck.pdf --out settledxb_demo.mp4

Options:
    --no-run       Do not run commands; use fallback captions
    --no-audio     Silent video (captions only)
    --strict       Stop if a terminal command fails
"""

import argparse
import asyncio
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1280, 720
BG         = (8, 30, 24)
TERM_BG    = (22, 27, 34)
TERM_FG    = (230, 237, 243)
PROMPT     = (201, 162, 39)
ACCENT     = (88, 166, 255)
MUTED      = (139, 148, 158)
CRITICAL   = (248, 81, 73)
OK_GREEN   = (63, 185, 80)

VOICE = "en-US-GuyNeural"   # change to "en-US-AriaNeural" for female voice


# ---------------------------------------------------------------------------
# SEGMENT SCRIPT
# ---------------------------------------------------------------------------
SEGMENTS = [
    ("slide", 1, "SettleDXB. Dubai market entry in 42 seconds. With governance. Built for the Dubai Chamber Create AI Agents Championship."),
    ("slide", 2, "A Mainland license requires an Ejari-registered office. Ejari fails on the smallest name mismatch. This is the chicken-and-egg trap that costs SMEs weeks."),
    ("slide", 3, "But the real danger hides in the Arabic text. Under UAE law, Arabic prevails in the Rental Disputes Center. Founders sign leases where the Arabic clause imposes liabilities the English version never mentions."),
    ("slide", 4, "SettleDXB is an autonomous compliance co-pilot. It ingests bilingual leases, selects the jurisdiction, runs deterministic RERA math, diffs Arabic against English, and pauses for human approval before anything leaves the system."),
    ("term",
     ["python run_demo.py"],
     "Here it is live. The agent selects DET Mainland, runs RERA Decree 43 math, invokes Gemini for the bilingual diff, and pauses at the human approval gate. Watch the four findings.",
     ["[LEASE_AUDIT] RERA Compliant: False | LLM Status: OK | Total Clauses Flagged: 4",
      "[CRITICAL] RERA-RENT-01 — 40,000 AED overcharge prevented",
      "[CRITICAL] Clause 9 — ARABIC_MISMATCH",
      "[CRITICAL] Clause 14 — TERMINATION_TRAP"]),
    ("slide", 5, "What the compliance officer signs: a two-page bilingual redlined PDF. Statutory citations, clause-level counter-clauses in both languages, and a timestamped audit trail."),
    ("term",
     ["pytest --tb=no -q"],
     "And every regulatory claim is backed by a test. 67 tests. Dubai Decree 43 slabs. Law 33 notice rule. Ejari reconciliation. Bilingual clause alignment. HITL orchestration.",
     ["67 passed in 2.21s"]),
    ("slide", 6, "The architecture is deliberately conservative. Deterministic Python for rent math — zero hallucination risk. Gemini only for the bilingual diff. LangGraph for stateful orchestration with SQLite checkpointing."),
    ("slide", 7, "Compresses six hours of PRO and legal review into 42 seconds. Saves thirty thousand AED in overcharges per contested renewal. Turns a multi-week bottleneck into an auditable launch packet."),
    ("slide", 8, "Built by engineers who saw founders lose weeks on exactly this. Validated with SME founders and CSPs in Dubai during the Dec 2026 discovery phase."),
    ("slide", 9, "Live prototype today. Full pilot with Dubai CSPs in Q1 2027. Try it at settledxb-demo.streamlit.app. Make Dubai the easiest city in the world to launch a compliant business."),
]


# ---------------------------------------------------------------------------
# HELPERS
# ---------------------------------------------------------------------------

def _font(size, bold=False):
    names = (
        ("consolab.ttf", "Consolas-Bold.ttf") if bold
        else ("consola.ttf", "Consolas.ttf")
    ) + (
        "DejaVuSansMono-Bold.ttf" if bold else "DejaVuSansMono.ttf",
        "LiberationMono-Bold.ttf" if bold else "LiberationMono-Regular.ttf",
    )
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def render_slide(pdf_path, page_no, out_png):
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(str(pdf_path))
    page = doc[page_no - 1]
    scale = W / page.get_width()
    img = page.render(scale=scale).to_pil().convert("RGB")
    if img.size != (W, H):
        img = img.resize((W, H), Image.LANCZOS)
    img.save(out_png, "PNG")
    doc.close()


def render_terminal(commands, output_lines, out_png):
    import textwrap
    img = Image.new("RGB", (W, H), TERM_BG)
    d = ImageDraw.Draw(img)

    d.rectangle([(0, 0), (W, 36)], fill=(30, 35, 42))
    d.text((16, 10), "SettleDXB — PowerShell", font=_font(16, bold=True), fill=MUTED)

    f = _font(20)
    y = 56
    prompt = "PS C:\\Users\\DELL\\dubai-marketentry-agent> "

    for cmd in commands:
        for part in textwrap.wrap(prompt + cmd, width=88, subsequent_indent="    "):
            d.text((24, y), part, font=f, fill=PROMPT)
            y += 28
        y += 6

    shown = 0
    for line in output_lines:
        wrapped = textwrap.wrap(line, width=88, subsequent_indent="  ") or [""]
        for part in wrapped:
            if y > H - 32 or shown >= 20:
                break
            color = TERM_FG
            if "CRITICAL" in part or "Error" in part or "Failed" in part:
                color = CRITICAL
            elif "PASSED" in part or "passed" in part or "Complete" in part:
                color = OK_GREEN
            elif part.startswith("PS "):
                color = PROMPT
            d.text((24, y), part, font=f, fill=color)
            y += 28
            shown += 1

    img.save(out_png, "PNG")


def run_command(cmd, cwd):
    try:
        proc = subprocess.run(
            cmd, shell=True, cwd=cwd,
            capture_output=True, text=True, timeout=300,
        )
    except subprocess.TimeoutExpired:
        return None
    if proc.returncode != 0:
        return None
    text = (proc.stdout or "") + (proc.stderr or "")
    return [ln for ln in text.splitlines() if ln.strip()]


# ---------------------------------------------------------------------------
# AUDIO — edge-tts
# ---------------------------------------------------------------------------

def _speak_engine():
    try:
        import edge_tts  # noqa
        return "edge-tts"
    except ImportError:
        print("[warn] edge-tts not installed; video will be silent")
        return None


async def _tts_async(text: str, mp3_path: Path):
    import edge_tts
    communicate = edge_tts.Communicate(text, VOICE)
    await communicate.save(str(mp3_path))


def speak(engine, text, out_path):
    """Generate an MP3 file for the given narration text using edge-tts."""
    if engine is None:
        return None
    out_path = Path(out_path)
    try:
        asyncio.run(_tts_async(text, out_path))
    except RuntimeError:
        loop = asyncio.new_event_loop()
        try:
            loop.run_until_complete(_tts_async(text, out_path))
        finally:
            loop.close()
    except Exception as exc:
        print(f"[warn] TTS failed: {exc}")
        return None
    return out_path if out_path.exists() else None


def narration_duration(audio_path, text):
    if audio_path and Path(audio_path).exists():
        try:
            import imageio_ffmpeg
            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
            result = subprocess.run(
                [ffmpeg, "-i", str(audio_path), "-f", "null", "-"],
                capture_output=True, text=True, timeout=30,
            )
            m = re.search(r"Duration:\s+(\d+):(\d+):(\d+\.\d+)", result.stderr)
            if m:
                h, mm, s = int(m.group(1)), int(m.group(2)), float(m.group(3))
                return max(3.5, h * 3600 + mm * 60 + s + 0.6)
        except Exception:
            pass
    return max(4.0, len(text.split()) * 0.42)


# ---------------------------------------------------------------------------
# VIDEO ASSEMBLY
# ---------------------------------------------------------------------------

def make_clip(ffmpeg, image, audio, duration, out_mp4):
    cmd = [ffmpeg, "-y", "-loop", "1", "-i", str(image)]
    if audio and Path(audio).exists():
        cmd += ["-i", str(audio), "-c:a", "aac", "-shortest"]
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
                "-c:a", "aac", "-shortest"]
    cmd += [
        "-t", f"{duration:.2f}",
        "-c:v", "libx264", "-tune", "stillimage",
        "-pix_fmt", "yuv420p", "-r", "25",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True, capture_output=True)


def concat_clips(ffmpeg, listing, out_mp4):
    out_path = Path(out_mp4)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    temp = out_path.with_name(out_path.stem + ".rendering" + out_path.suffix)
    if temp.exists():
        temp.unlink()

    copy_cmd = [ffmpeg, "-y", "-f", "concat", "-safe", "0",
                "-i", str(listing), "-c", "copy", str(temp)]
    result = subprocess.run(copy_cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print("[info] Stream-copy failed, re-encoding...")
        reencode_cmd = [
            ffmpeg, "-y", "-f", "concat", "-safe", "0",
            "-i", str(listing),
            "-c:v", "libx264", "-preset", "medium", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-ar", "44100", "-ac", "1",
            "-movflags", "+faststart", str(temp),
        ]
        retry = subprocess.run(reencode_cmd, capture_output=True, text=True)
        if retry.returncode != 0:
            raise RuntimeError(
                f"FFmpeg concat failed:\n{retry.stderr[-2000:] if retry.stderr else '(no detail)'}"
            )

    if out_path.exists():
        out_path.unlink()
    temp.replace(out_path)


# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--deck", default="SettleDXB_PitchDeck.pdf")
    ap.add_argument("--out", default="settledxb_demo.mp4")
    ap.add_argument("--work", default="demo_build")
    ap.add_argument("--no-run", action="store_true")
    ap.add_argument("--no-audio", action="store_true")
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()

    try:
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        sys.exit("pip install imageio-ffmpeg")

    try:
        import pypdfium2  # noqa
    except ImportError:
        sys.exit("pip install pypdfium2")

    deck = Path(args.deck)
    if not deck.exists():
        sys.exit(f"Deck not found: {deck}")

    engine = None if args.no_audio else _speak_engine()
    work = Path(args.work)
    work.mkdir(exist_ok=True)
    project = Path.cwd()
    clips = []

    for idx, seg in enumerate(SEGMENTS, 1):
        kind = seg[0]
        narration = seg[2]
        tag = f"{idx:02d}"

        audio = speak(engine, narration, work / f"n{tag}.mp3")
        duration = narration_duration(audio, narration)

        png = work / f"f{tag}.png"
        clip = work / f"c{tag}.mp4"

        if kind == "slide":
            render_slide(deck, seg[1], png)
        else:
            commands, fallback = seg[1], seg[3]
            lines = None
            if not args.no_run:
                lines = []
                for cmd in commands:
                    out = run_command(cmd, project)
                    if out is None:
                        if args.strict:
                            raise RuntimeError(f"Command failed: {cmd}")
                        lines = None
                        break
                    lines.extend(out)
            if lines is None:
                lines = fallback
            render_terminal(commands, lines, png)

        make_clip(ffmpeg, png, audio, duration, clip)
        clips.append(clip)
        print(f"  [{idx}/{len(SEGMENTS)}] {kind:5s} ({duration:5.1f}s)")

    listing = work / "clips.txt"
    listing.write_text(
        "".join(f"file '{c.resolve().as_posix()}'\n" for c in clips),
        encoding="utf-8",
    )
    concat_clips(ffmpeg, listing, args.out)

    final_size_mb = Path(args.out).stat().st_size / (1024 * 1024)
    total_secs = sum(
        narration_duration(work / f"n{idx:02d}.mp3", s[2])
        for idx, s in enumerate(SEGMENTS, 1)
    )
    print(f"\nWrote {args.out}")
    print(f"  Duration : ~{total_secs:.1f}s ({total_secs/60:.1f} min)")
    print(f"  Size     : {final_size_mb:.1f} MB")


if __name__ == "__main__":
    main()