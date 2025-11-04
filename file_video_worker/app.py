import os
import pathlib
from typing import List, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from lxml import etree
from moviepy.editor import ImageClip, AudioFileClip, concatenate_videoclips
import imageio_ffmpeg


DATA_DIR = pathlib.Path("/data")
OUTPUT_DIR = DATA_DIR / "output"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="File Video Worker", version="0.1.0")


class ScanResponse(BaseModel):
    xml_files: List[str]
    other_files: List[str]


class GenerateRequest(BaseModel):
    xml_path: str  # absolute path under /data or relative to /data
    output_name: Optional[str] = None  # optional custom name, default from xml basename
    width: int = 1280
    height: int = 720
    fps: int = 24


class GenerateResponse(BaseModel):
    output_path: str
    clips_count: int
    audio_attached: bool


def _resolve_path(p: str) -> pathlib.Path:
    candidate = pathlib.Path(p)
    if not candidate.is_absolute():
        candidate = DATA_DIR / candidate
    return candidate.resolve()


@app.get("/scan", response_model=ScanResponse)
def scan():
    if not DATA_DIR.exists():
        raise HTTPException(status_code=404, detail=f"DATA_DIR {DATA_DIR} does not exist")

    xml_files: List[str] = []
    other_files: List[str] = []
    for root, _, files in os.walk(DATA_DIR):
        for f in files:
            full = pathlib.Path(root) / f
            rel = str(full).replace(str(DATA_DIR), "").lstrip(os.sep)
            if f.lower().endswith(".xml"):
                xml_files.append(rel)
            else:
                other_files.append(rel)
    return ScanResponse(xml_files=xml_files, other_files=other_files)


class OrganizeResponse(BaseModel):
    moved: List[str]
    target_dirs: List[str]


@app.post("/organize", response_model=OrganizeResponse)
def organize():
    """
    Organize files under /data into categorized subfolders:
    - XML -> /data/xml
    - Images (jpg/png/jpeg/webp) -> /data/images
    - Audio (mp3/wav/m4a) -> /data/audio
    - Video (mp4/mov/mkv) -> /data/video
    Others remain unchanged.
    """
    categories = {
        "xml": {".xml"},
        "images": {".jpg", ".jpeg", ".png", ".webp"},
        "audio": {".mp3", ".wav", ".m4a"},
        "video": {".mp4", ".mov", ".mkv"},
    }

    moved: List[str] = []
    target_dirs: List[str] = []
    for root, _, files in os.walk(DATA_DIR):
        # skip output dir and category dirs
        if pathlib.Path(root) == OUTPUT_DIR:
            continue
        if pathlib.Path(root).name in categories.keys():
            continue

        for f in files:
            full = pathlib.Path(root) / f
            ext = full.suffix.lower()
            target_cat = None
            for cat, exts in categories.items():
                if ext in exts:
                    target_cat = cat
                    break
            if not target_cat:
                continue
            dest_dir = DATA_DIR / target_cat
            dest_dir.mkdir(parents=True, exist_ok=True)
            target_dirs.append(str(dest_dir))
            dest = dest_dir / f
            if str(full) == str(dest):
                continue
            try:
                full.replace(dest)
                moved.append(f"{full} -> {dest}")
            except Exception:
                # ignore move errors for now
                pass

    return OrganizeResponse(moved=moved, target_dirs=sorted(set(target_dirs)))


@app.post("/generate", response_model=GenerateResponse)
def generate(req: GenerateRequest):
    xml_abs = _resolve_path(req.xml_path)
    if not xml_abs.exists():
        raise HTTPException(status_code=404, detail=f"XML not found: {xml_abs}")

    # Parse XML, expected schema:
    # <video>
    #   <clips>
    #     <clip type="image" src="path/to/img.jpg" duration="3" />
    #     ...
    #   </clips>
    #   <audio src="path/to/audio.mp3" start="0" /> (optional)
    # </video>
    tree = etree.parse(str(xml_abs))
    root = tree.getroot()

    clips_node = root.find("clips")
    if clips_node is None:
        raise HTTPException(status_code=400, detail="XML missing <clips> node")

    clips: List[ImageClip] = []
    for clip_node in clips_node.findall("clip"):
        ctype = clip_node.get("type", "image")
        src = clip_node.get("src")
        duration_s = float(clip_node.get("duration", "3"))
        if not src:
            raise HTTPException(status_code=400, detail="clip missing src")
        src_abs = _resolve_path(src)
        if not src_abs.exists():
            raise HTTPException(status_code=404, detail=f"clip src not found: {src_abs}")

        if ctype == "image":
            img = ImageClip(str(src_abs)).set_duration(duration_s)
            img = img.resize(newsize=(req.width, req.height))
            clips.append(img)
        else:
            raise HTTPException(status_code=400, detail=f"unsupported clip type: {ctype}")

    if not clips:
        raise HTTPException(status_code=400, detail="no clips parsed from XML")

    video = concatenate_videoclips(clips, method="compose")

    audio_node = root.find("audio")
    audio_attached = False
    if audio_node is not None:
        audio_src = audio_node.get("src")
        start = float(audio_node.get("start", "0"))
        if audio_src:
            audio_abs = _resolve_path(audio_src)
            if not audio_abs.exists():
                raise HTTPException(status_code=404, detail=f"audio src not found: {audio_abs}")
            audio = AudioFileClip(str(audio_abs))
            if start > 0:
                audio = audio.subclip(start)
            video = video.set_audio(audio)
            audio_attached = True

    # Ensure ffmpeg is available (imageio-ffmpeg)
    _ = imageio_ffmpeg.get_ffmpeg_exe()

    output_name = req.output_name or (xml_abs.stem + ".mp4")
    output_path = OUTPUT_DIR / output_name

    # Write video
    video.write_videofile(
        str(output_path),
        fps=req.fps,
        codec="libx264",
        audio_codec="aac",
        verbose=False,
        logger=None,
    )

    # Close clips to release resources
    try:
        video.close()
        for c in clips:
            c.close()
    except Exception:
        pass

    return GenerateResponse(
        output_path=str(output_path),
        clips_count=len(clips),
        audio_attached=audio_attached,
    )