"""Serveur FastAPI — backend manga recap (déployable sur Render ou en local)."""

import asyncio
import json
import os
import shutil
import subprocess
import threading
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

import numpy as np
import soundfile as sf
from fastapi import FastAPI, File, Form, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from google import genai
from google.genai import types
from pdf2image import convert_from_path


# === État global des jobs ===
jobs: dict[str, dict] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    # Cleanup à l'arrêt
    for job_id in list(jobs.keys()):
        job_dir = f"/tmp/manga_jobs/{job_id}"
        if os.path.exists(job_dir):
            shutil.rmtree(job_dir, ignore_errors=True)


app = FastAPI(title="Manga Recap Worker", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def update_job(job_id: str, **kwargs):
    """Met à jour le statut d'un job."""
    if job_id in jobs:
        jobs[job_id].update(kwargs)
        jobs[job_id]["updated_at"] = time.time()


def process_job(job_id: str, pdf_path: str, config: dict):
    """Pipeline complet exécuté dans un thread séparé."""
    job_dir = f"/tmp/manga_jobs/{job_id}"
    temp_dir = os.path.join(job_dir, "temp")
    os.makedirs(temp_dir, exist_ok=True)

    try:
        gemini_key = config["gemini_api_key"]
        language = config.get("language", "fr")
        tts_voice = config.get("tts_voice", "ff_siwis")
        video_w = config.get("video_width", 1080)
        video_h = config.get("video_height", 1920)
        fps = config.get("fps", 24)

        # === ÉTAPE 1 : PDF → Images ===
        update_job(job_id, status="extracting", step=1, step_label="Extraction des pages", progress=0)

        pages = convert_from_path(pdf_path, dpi=200)
        image_paths = []
        for i, page in enumerate(pages):
            path = os.path.join(temp_dir, f"page_{i:04d}.jpg")
            page.save(path, "JPEG", quality=92)
            image_paths.append(path)
            update_job(job_id, progress=int((i + 1) / len(pages) * 100))

        update_job(job_id, total_pages=len(image_paths))

        # === ÉTAPE 2 : Images → Script (Gemini Vision) ===
        update_job(job_id, status="scripting", step=2, step_label="Génération du script (Gemini)", progress=0)

        client = genai.Client(api_key=gemini_key)

        narration_style = """Tu es un narrateur dramatique de vidéos manga recap sur YouTube.
Tu analyses les images de manga et tu crées une narration captivante.
- Utilise un ton dramatique et engageant
- Décris l'action, les émotions, les rebondissements
- Fais des phrases courtes et percutantes
- Ne décris pas les bulles de texte mot à mot, raconte l'histoire
- Chaque segment doit durer entre 10 et 30 secondes à la lecture"""

        parts = []
        parts.append(types.Part.from_text(text=f"""{narration_style}

Tu reçois {len(image_paths)} pages de manga dans l'ordre.
Analyse CHAQUE page et génère une narration pour chacune.

IMPORTANT :
- Réponds en {language}
- Suis l'ordre des pages
- Chaque narration = 2-4 phrases maximum
- Ton dramatique, comme un vrai YouTubeur manga

Réponds UNIQUEMENT en JSON valide, format :
[
  {{"page": 0, "narration": "texte narration page 1..."}},
  {{"page": 1, "narration": "texte narration page 2..."}},
  ...
]
"""))

        for i, path in enumerate(image_paths):
            parts.append(types.Part.from_text(text=f"--- Page {i+1} ---"))
            with open(path, "rb") as f:
                parts.append(types.Part.from_bytes(data=f.read(), mime_type="image/jpeg"))

        update_job(job_id, progress=50)

        response = client.models.generate_content(
            model="gemini-2.0-flash",
            contents=[types.Content(role="user", parts=parts)],
            config=types.GenerateContentConfig(
                temperature=0.8,
                max_output_tokens=65536,
            ),
        )

        text = response.text.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[1]
            text = text.rsplit("```", 1)[0]

        segments = json.loads(text)
        update_job(job_id, progress=100, total_segments=len(segments))

        # === ÉTAPE 3 : Script → Audio (Kokoro TTS) ===
        update_job(job_id, status="tts", step=3, step_label="Génération audio (Kokoro TTS)", progress=0)

        from kokoro import KPipeline
        pipeline = KPipeline(lang_code=language[0:1])

        for i, seg in enumerate(segments):
            audio_path = os.path.join(temp_dir, f"audio_{i:04d}.wav")

            samples_list = []
            for result in pipeline(seg["narration"], voice=tts_voice, speed=1.0):
                if result.audio is not None:
                    samples_list.append(result.audio.numpy())

            if samples_list:
                audio_data = np.concatenate(samples_list)
                sf.write(audio_path, audio_data, 24000)
                seg["audio_path"] = audio_path
                seg["duration"] = len(audio_data) / 24000
            else:
                seg["audio_path"] = None
                seg["duration"] = 3.0

            update_job(job_id, progress=int((i + 1) / len(segments) * 100))

        # === ÉTAPE 4 : Assemblage vidéo (FFmpeg + fond flou) ===
        update_job(job_id, status="rendering", step=4, step_label="Assemblage vidéo (FFmpeg)", progress=0)

        frames_dir = os.path.join(temp_dir, "frames")
        os.makedirs(frames_dir, exist_ok=True)

        # 4a. Frames avec fond flou
        frame_paths = []
        for i, seg in enumerate(segments):
            page_idx = seg["page"]
            img_path = image_paths[page_idx] if page_idx < len(image_paths) else image_paths[-1]
            frame_path = os.path.join(frames_dir, f"frame_{i:04d}.jpg")

            filter_complex = (
                f"[0:v]split=2[bg][fg];"
                f"[bg]scale={video_w}:{video_h}:force_original_aspect_ratio=increase,"
                f"crop={video_w}:{video_h},gblur=sigma=20[blurred];"
                f"[fg]scale={video_w}:{video_h}:force_original_aspect_ratio=decrease[sharp];"
                f"[blurred][sharp]overlay=(W-w)/2:(H-h)/2[out]"
            )

            subprocess.run([
                "ffmpeg", "-y", "-i", img_path,
                "-filter_complex", filter_complex,
                "-map", "[out]", "-frames:v", "1", "-q:v", "2",
                frame_path,
            ], capture_output=True, check=True)

            frame_paths.append(frame_path)
            update_job(job_id, progress=int((i + 1) / len(segments) * 30))

        # 4b. Clips individuels avec Ken Burns
        clip_paths = []
        for i, seg in enumerate(segments):
            duration = seg["duration"]
            frame_path = frame_paths[i]
            audio_path = seg.get("audio_path")
            clip_path = os.path.join(temp_dir, f"clip_{i:04d}.mp4")

            total_frames = max(int(duration * fps), 1)

            cmd = ["ffmpeg", "-y", "-loop", "1", "-i", frame_path]

            if audio_path and os.path.exists(audio_path):
                cmd.extend(["-i", audio_path])

            cmd.extend([
                "-filter_complex",
                f"[0:v]zoompan=z='1+0.05*on/{total_frames}':d={total_frames}:s={video_w}x{video_h}:fps={fps}[v]",
                "-map", "[v]",
            ])

            if audio_path and os.path.exists(audio_path):
                cmd.extend(["-map", "1:a", "-c:a", "aac", "-b:a", "192k"])

            cmd.extend([
                "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-preset", "fast", "-t", str(duration), clip_path,
            ])

            subprocess.run(cmd, capture_output=True, check=True)
            clip_paths.append(clip_path)
            update_job(job_id, progress=30 + int((i + 1) / len(segments) * 50))

        # 4c. Concaténation finale
        update_job(job_id, progress=85)

        concat_list_path = os.path.join(temp_dir, "concat_list.txt")
        with open(concat_list_path, "w") as f:
            for clip_path in clip_paths:
                f.write(f"file '{clip_path}'\n")

        output_path = os.path.join(job_dir, "output.mp4")

        subprocess.run([
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0", "-i", concat_list_path,
            "-c:v", "libx264", "-c:a", "aac",
            "-pix_fmt", "yuv420p", "-preset", "medium",
            output_path,
        ], capture_output=True, check=True)

        file_size = os.path.getsize(output_path) / 1024 / 1024
        total_duration = sum(s["duration"] for s in segments)

        update_job(
            job_id,
            status="done",
            step=4,
            step_label="Terminé",
            progress=100,
            output_path=output_path,
            file_size_mb=round(file_size, 1),
            total_duration=round(total_duration, 1),
        )

        # Nettoyage des fichiers temporaires (garder seulement output.mp4)
        shutil.rmtree(temp_dir, ignore_errors=True)

    except Exception as e:
        update_job(job_id, status="error", error=str(e))


# === ROUTES API ===

@app.get("/api/health")
async def health():
    return {"status": "ok", "service": "manga-recap-worker"}


# Keep legacy root health check
@app.get("/api/status/{job_id}")
async def status(job_id: str):
    """Retourne le statut d'un job."""
    if job_id not in jobs:
        return JSONResponse(status_code=404, content={"error": "Job non trouvé"})

    job = jobs[job_id].copy()
    job.pop("output_path", None)
    return job


@app.post("/api/generate")
async def generate(
    pdf: UploadFile = File(...),
    gemini_api_key: str = Form(...),
    language: str = Form("fr"),
    tts_voice: str = Form("ff_siwis"),
    video_width: int = Form(1080),
    video_height: int = Form(1920),
):
    """Lance la génération d'une vidéo manga recap."""
    job_id = str(uuid.uuid4())[:8]
    job_dir = f"/tmp/manga_jobs/{job_id}"
    os.makedirs(job_dir, exist_ok=True)

    pdf_path = os.path.join(job_dir, pdf.filename)
    with open(pdf_path, "wb") as f:
        content = await pdf.read()
        f.write(content)

    jobs[job_id] = {
        "id": job_id,
        "status": "queued",
        "step": 0,
        "step_label": "En attente",
        "progress": 0,
        "created_at": time.time(),
        "updated_at": time.time(),
        "filename": pdf.filename,
    }

    config = {
        "gemini_api_key": gemini_api_key,
        "language": language,
        "tts_voice": tts_voice,
        "video_width": video_width,
        "video_height": video_height,
    }

    thread = threading.Thread(target=process_job, args=(job_id, pdf_path, config))
    thread.daemon = True
    thread.start()

    return {"job_id": job_id}


@app.get("/api/download/{job_id}")
async def download(job_id: str):
    """Télécharge la vidéo générée."""
    if job_id not in jobs:
        return JSONResponse(status_code=404, content={"error": "Job non trouvé"})

    job = jobs[job_id]
    if job["status"] != "done":
        return JSONResponse(status_code=400, content={"error": "Vidéo pas encore prête"})

    output_path = job.get("output_path")
    if not output_path or not os.path.exists(output_path):
        return JSONResponse(status_code=404, content={"error": "Fichier introuvable"})

    filename = os.path.splitext(job["filename"])[0] + "_recap.mp4"
    return FileResponse(output_path, filename=filename, media_type="video/mp4")


@app.get("/api/jobs")
async def list_jobs():
    """Liste tous les jobs."""
    result = []
    for job in jobs.values():
        j = job.copy()
        j.pop("output_path", None)
        result.append(j)
    return result


# === Serve static frontend (Next.js export) ===
static_dir = Path(__file__).parent / "static"
if static_dir.exists():
    app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="static")
