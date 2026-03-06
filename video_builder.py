"""Étape 4 : Assembler les images + audio en vidéo avec fond flou via FFmpeg."""

import json
import os
import subprocess
import config


def _build_frame_with_blur(image_path: str, output_path: str):
    """Crée une frame composée : fond flou + image nette centrée.

    Utilise FFmpeg pour :
    1. Prendre l'image originale, la zoomer et flouter → fond
    2. Redimensionner l'image pour qu'elle tienne dans le cadre
    3. Superposer l'image nette sur le fond flou
    """
    w = config.VIDEO_WIDTH
    h = config.VIDEO_HEIGHT

    # Filtre FFmpeg :
    # [0] = image source
    # Branche 1 (fond) : scale pour remplir le cadre (crop si besoin) + flou gaussien
    # Branche 2 (avant-plan) : scale pour tenir dans le cadre (fit, pas crop)
    # Overlay : centrer l'avant-plan sur le fond
    filter_complex = (
        f"[0:v]split=2[bg][fg];"
        f"[bg]scale={w}:{h}:force_original_aspect_ratio=increase,"
        f"crop={w}:{h},gblur=sigma=20[blurred];"
        f"[fg]scale={w}:{h}:force_original_aspect_ratio=decrease[sharp];"
        f"[blurred][sharp]overlay=(W-w)/2:(H-h)/2[out]"
    )

    cmd = [
        "ffmpeg", "-y",
        "-i", image_path,
        "-filter_complex", filter_complex,
        "-map", "[out]",
        "-frames:v", "1",
        "-q:v", "2",
        output_path,
    ]

    subprocess.run(cmd, capture_output=True, check=True)


def build_video(segments: list[dict], image_paths: list[str], output_path: str = None) -> str:
    """Assemble les images et audios en vidéo avec fond flou via FFmpeg.

    Pour chaque segment :
    - Crée une frame composite (fond flou + image nette)
    - Affiche la frame pendant la durée de l'audio
    - Effet Ken Burns (léger zoom progressif)

    Args:
        segments: Liste enrichie avec "audio_path" et "duration"
        image_paths: Chemins des images extraites du PDF
        output_path: Chemin du fichier vidéo de sortie

    Returns:
        Chemin de la vidéo générée
    """
    if output_path is None:
        output_path = os.path.join(config.OUTPUT_DIR, "manga_recap.mp4")

    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    frames_dir = os.path.join(config.TEMP_DIR, "frames")
    os.makedirs(frames_dir, exist_ok=True)

    # === Étape 1 : Générer les frames composites (fond flou + image nette) ===
    print("[VIDEO] Génération des frames avec fond flou...")
    frame_paths = []
    for i, seg in enumerate(segments):
        page_idx = seg["page"]
        if page_idx < len(image_paths):
            img_path = image_paths[page_idx]
        else:
            img_path = image_paths[-1]

        frame_path = os.path.join(frames_dir, f"frame_{i:04d}.jpg")
        _build_frame_with_blur(img_path, frame_path)
        frame_paths.append(frame_path)
        print(f"  → Frame {i+1}/{len(segments)}")

    # === Étape 2 : Générer un clip par segment (image + audio + Ken Burns) ===
    print("[VIDEO] Création des clips individuels...")
    clip_paths = []

    for i, seg in enumerate(segments):
        duration = seg["duration"]
        frame_path = frame_paths[i]
        audio_path = seg.get("audio_path")
        clip_path = os.path.join(config.TEMP_DIR, f"clip_{i:04d}.mp4")

        w = config.VIDEO_WIDTH
        h = config.VIDEO_HEIGHT
        fps = config.VIDEO_FPS

        # Ken Burns : zoom de 1.0 à 1.05 sur la durée
        # zoompan: z = zoom, d = durée en frames, s = taille sortie
        total_frames = int(duration * fps)
        if total_frames < 1:
            total_frames = 1

        # Construire la commande FFmpeg
        cmd = [
            "ffmpeg", "-y",
            "-loop", "1",
            "-i", frame_path,
        ]

        if audio_path and os.path.exists(audio_path):
            cmd.extend(["-i", audio_path])

        # Filtre zoompan pour Ken Burns
        cmd.extend([
            "-filter_complex",
            (
                f"[0:v]zoompan=z='1+0.05*on/{total_frames}':"
                f"d={total_frames}:s={w}x{h}:fps={fps}[v]"
            ),
            "-map", "[v]",
        ])

        if audio_path and os.path.exists(audio_path):
            cmd.extend(["-map", "1:a", "-c:a", "aac", "-b:a", "192k"])

        cmd.extend([
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
            "-preset", "fast",
            "-t", str(duration),
            clip_path,
        ])

        subprocess.run(cmd, capture_output=True, check=True)
        clip_paths.append(clip_path)
        print(f"  → Clip {i+1}/{len(segments)} : {duration:.1f}s")

    # === Étape 3 : Concaténer tous les clips ===
    print(f"\n[VIDEO] Concaténation de {len(clip_paths)} clips...")

    # Fichier liste pour FFmpeg concat
    concat_list_path = os.path.join(config.TEMP_DIR, "concat_list.txt")
    with open(concat_list_path, "w") as f:
        for clip_path in clip_paths:
            f.write(f"file '{clip_path}'\n")

    cmd = [
        "ffmpeg", "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", concat_list_path,
        "-c:v", "libx264",
        "-c:a", "aac",
        "-pix_fmt", "yuv420p",
        "-preset", "medium",
        output_path,
    ]

    subprocess.run(cmd, capture_output=True, check=True)

    print(f"\n[VIDEO] Vidéo générée : {output_path}")
    return output_path


if __name__ == "__main__":
    import glob

    script_path = os.path.join(config.TEMP_DIR, "script.json")
    images = sorted(glob.glob(os.path.join(config.TEMP_DIR, "page_*.jpg")))

    if not os.path.exists(script_path) or not images:
        print("Fichiers manquants. Lance les étapes précédentes d'abord.")
        exit(1)

    with open(script_path, "r", encoding="utf-8") as f:
        segments = json.load(f)

    for s in segments:
        if "audio_path" not in s:
            print("Les segments n'ont pas d'audio. Lance tts_engine.py d'abord.")
            exit(1)

    build_video(segments, images)
