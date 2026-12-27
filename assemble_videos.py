"""
assemble_videos.py
Assembles the Dubai Chamber Create AI Agents Championship video deliverables:
  1. Composites your real corner webcam narration onto raw_app_demo.webm
     with a mandatory "SAMPLE / SYNTHETIC DATA" badge -> SettleDXB_Demo_120s.mp4
  2. Embeds SettleDXB_Demo_120s.mp4 directly onto Slide 4 of your .pptx
     -> SettleDXB_Pitch_Deck_With_Demo.pptx
  3. Renders slides & stitches the 6-minute Pitch Video with continuous webcam
     and Slide 4 demo playback -> SettleDXB_Pitch_6min.mp4

Prerequisites:
    pip install moviepy python-pptx pillow
    Input files in video_build/:
      - raw_app_demo.webm      (from record_live_demo.py)
      - demo_webcam.mp4        (your 120s webcam narration)
      - pitch_webcam.mp4       (optional: your ~4-min deck narration)
    Optional:
      - SettleDXB_Pitch_Deck.pptx (in project root or video_build/)
"""

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
# Compatibility fix for MoviePy 1.0.3 with Pillow 10+
if not hasattr(Image, "ANTIALIAS"):
    Image.ANTIALIAS = Image.Resampling.LANCZOS
from pptx import Presentation
from pptx.util import Inches
from moviepy.editor import (
    VideoFileClip,
    ImageClip,
    CompositeVideoClip,
    concatenate_videoclips,
)
import fitz  # PyMuPDF for auto-converting pitch_deck.pdf to PNGs

# ---------------------------------------------------------------------------
# Paths & Constants
# ---------------------------------------------------------------------------
BUILD_DIR = Path("video_build")
BUILD_DIR.mkdir(parents=True, exist_ok=True)

RAW_APP_VIDEO = BUILD_DIR / "raw_app_demo.webm"
DEMO_WEBCAM = BUILD_DIR / "demo_webcam.mp4"
PITCH_WEBCAM = BUILD_DIR / "pitch_webcam.mp4"

OUT_DEMO_MP4 = BUILD_DIR / "SettleDXB_Demo_120s.mp4"
OUT_PPTX = BUILD_DIR / "SettleDXB_Pitch_Deck_With_Demo.pptx"
OUT_PITCH_MP4 = BUILD_DIR / "SettleDXB_Pitch_6min.mp4"

SOURCE_PPTX = Path("SettleDXB_Pitch_Deck.pptx")
TARGET_W, TARGET_H = 1920, 1080
BADGE_PATH = BUILD_DIR / "_sample_data_badge.png"


def create_sample_data_badge(text: str = "SAMPLE / SYNTHETIC DATA") -> Path:
    """Generates a crisp semi-transparent top-right badge PNG using Pillow."""
    w, h = 420, 54
    img = Image.new("RGBA", (w, h), (15, 23, 42, 215))  # Slate-900 translucent
    draw = ImageDraw.Draw(img)
    draw.rectangle([(0, 0), (w - 1, h - 1)], outline=(217, 119, 6, 255), width=3)  # Amber border
    try:
        font = ImageFont.truetype("arial.ttf", 22)
    except Exception:
        font = ImageFont.load_default()
    draw.text((24, 14), text, fill=(248, 250, 252, 255), font=font)
    img.save(BADGE_PATH)
    return BADGE_PATH


def build_120s_demo() -> Path:
    """
    Composites corner webcam + 'SAMPLE / SYNTHETIC DATA' badge over the
    Playwright app recording and caps duration at 120.0 seconds.
    """
    if not RAW_APP_VIDEO.exists():
        raise FileNotFoundError(f"Missing {RAW_APP_VIDEO}. Run record_live_demo.py first.")
    if not DEMO_WEBCAM.exists():
        raise FileNotFoundError(f"Missing {DEMO_WEBCAM}. Record your 120s webcam take first.")

    print("[1/3] Building SettleDXB_Demo_120s.mp4 ...")
    app_clip = VideoFileClip(str(RAW_APP_VIDEO)).resize((TARGET_W, TARGET_H))
    cam_clip = VideoFileClip(str(DEMO_WEBCAM))

    # Sync duration strictly to <= 120s
    target_duration = min(120.0, cam_clip.duration)
    cam_clip = cam_clip.subclip(0, target_duration)

    # Speed up app recording slightly if it is longer than narration, else loop/hold last frame
    if app_clip.duration > target_duration:
        speed_factor = app_clip.duration / target_duration
        app_clip = app_clip.speedx(factor=speed_factor).subclip(0, target_duration)
    else:
        app_clip = app_clip.set_duration(target_duration)

    # Picture-in-picture webcam in bottom-right corner (22% width)
    pip_w = int(TARGET_W * 0.22)
    cam_pip = cam_clip.resize(width=pip_w).set_position((TARGET_W - pip_w - 36, TARGET_H - int(pip_w * 0.5625) - 36))

    # Mandatory top-right "SAMPLE / SYNTHETIC DATA" badge
    badge_png = create_sample_data_badge()
    badge_clip = (
        ImageClip(str(badge_png))
        .set_duration(target_duration)
        .set_position((TARGET_W - 420 - 36, 28))
    )

    final_demo = CompositeVideoClip([app_clip, cam_pip, badge_clip], size=(TARGET_W, TARGET_H))
    final_demo = final_demo.set_audio(cam_clip.audio).set_duration(target_duration)

    final_demo.write_videofile(
        str(OUT_DEMO_MP4),
        fps=24,
        codec="libx264",
        audio_codec="aac",
        preset="ultrafast",
        threads=4,
    )
    app_clip.close()
    cam_clip.close()
    final_demo.close()
    print(f"[SUCCESS] Saved {OUT_DEMO_MP4}")
    return OUT_DEMO_MP4


def embed_demo_into_slide4(demo_mp4: Path) -> None:
    """Embeds SettleDXB_Demo_120s.mp4 onto Slide 4 (index 4) of the PPTX."""
    if not SOURCE_PPTX.exists():
        print(f"[SKIP] {SOURCE_PPTX} not found; skipping PPTX movie embedding.")
        return

    print("[2/3] Embedding 120s demo into Slide 4 of PPTX ...")
    prs = Presentation(str(SOURCE_PPTX))
    # Index 0 = Cover, 1 = Slide 1, 2 = Slide 2, 3 = Slide 3, 4 = Slide 4
    slide_idx = min(4, len(prs.slides) - 1)
    slide = prs.slides[slide_idx]

    left = Inches(1.4)
    top = Inches(1.9)
    width = Inches(10.5)
    height = Inches(5.0)
    slide.shapes.add_movie(str(demo_mp4), left, top, width, height, mime_type="video/mp4")
    prs.save(str(OUT_PPTX))
    print(f"[SUCCESS] Saved {OUT_PPTX}")


def build_6min_pitch(demo_mp4: Path) -> None:
    """
    Combines all Pitch Deck slides (auto-converted from pitch_deck.pdf if needed)
    with pitch_webcam.mp4 (corner PiP + narration audio) and embeds the 120s demo
    at Slide 4 into a single 1080p master MP4 (<= 360s).
    """
    slides_dir = BUILD_DIR / "slides"
    slides_dir.mkdir(parents=True, exist_ok=True)
    slide_pngs = sorted(slides_dir.glob("*.png"))

    # Auto-convert PDF pitch deck to PNGs if video_build/slides/ is empty
    if not slide_pngs:
        pdf_candidates = [
            BUILD_DIR / "pitch_deck.pdf",
            Path("pitch_deck.pdf"),
            BUILD_DIR / "SettleDXB_Pitch_Deck.pdf",
            Path("SettleDXB_Pitch_Deck.pdf"),
        ]
        pdf_path = next((p for p in pdf_candidates if p.exists()), None)
        if pdf_path:
            print(f"[INFO] Converting {pdf_path} to slide PNGs ...")
            doc = fitz.open(str(pdf_path))
            for i, page in enumerate(doc):
                pix = page.get_pixmap(dpi=150)
                out_png = slides_dir / f"slide_{i:02d}.png"
                pix.save(str(out_png))
            doc.close()
            slide_pngs = sorted(slides_dir.glob("*.png"))

    if not PITCH_WEBCAM.exists() or not slide_pngs:
        print(
            "[SKIP] To build the 6-min pitch MP4, ensure pitch_webcam.mp4 is in "
            "video_build/ and either pitch_deck.pdf is present or PNGs are in video_build/slides/."
        )
        return

    print(f"[3/3] Stitching SettleDXB_Pitch_6min.mp4 with {len(slide_pngs)} slides ...")
    pitch_cam = VideoFileClip(str(PITCH_WEBCAM))
    demo_clip = VideoFileClip(str(demo_mp4)).resize((TARGET_W, TARGET_H))

    # Split pitch narration evenly across non-demo slides (max 240s + 120s demo = 360s)
    deck_dur = min(240.0, pitch_cam.duration)
    per_slide = deck_dur / max(1, len(slide_pngs))
    pip_w = int(TARGET_W * 0.20)
    pip_pos = (TARGET_W - pip_w - 32, TARGET_H - int(pip_w * 0.5625) - 32)

    segments = []
    cam_cursor = 0.0
    for idx, img_path in enumerate(slide_pngs):
        # Slice matching segment of pitch webcam + audio for this slide
        end_t = min(pitch_cam.duration, cam_cursor + per_slide)
        actual_dur = max(0.5, end_t - cam_cursor)
        slide_bg = ImageClip(str(img_path)).resize((TARGET_W, TARGET_H)).set_duration(actual_dur)
        cam_seg = (
            pitch_cam.subclip(cam_cursor, end_t)
            .resize(width=pip_w)
            .set_position(pip_pos)
        )
        comp = CompositeVideoClip([slide_bg, cam_seg], size=(TARGET_W, TARGET_H))
        comp = comp.set_audio(cam_seg.audio).set_duration(actual_dur)
        segments.append(comp)
        cam_cursor = end_t

        # Embed the 2-minute live demo right after Slide 4 (index 3)
        if idx == 3:
            segments.append(demo_clip)

    if len(slide_pngs) <= 3:
        segments.append(demo_clip)

    stitched = concatenate_videoclips(segments, method="compose")
    stitched = stitched.subclip(0, min(360.0, stitched.duration))
    stitched.write_videofile(
        str(OUT_PITCH_MP4),
        fps=24,
        codec="libx264",
        audio_codec="aac",
        preset="ultrafast",
        threads=4,
    )
    pitch_cam.close()
    demo_clip.close()
    stitched.close()
    print(f"[SUCCESS] Saved {OUT_PITCH_MP4}")


if __name__ == "__main__":
    demo_path = build_120s_demo()
    embed_demo_into_slide4(demo_path)
    build_6min_pitch(demo_path)