#!/usr/bin/env python3
"""
🎬 Manga Recap Video Generator
Pipeline automatisé : PDF → Images → Script → Audio → Vidéo

Usage:
    python main.py <fichier.pdf> [--output nom_video.mp4]
"""

import argparse
import os
import shutil
import sys
import time

import config
from pdf_extractor import extract_pages
from script_generator import generate_script
from tts_engine import generate_audio_segments
from video_builder import build_video


def clean_temp():
    """Nettoie le dossier temporaire."""
    if os.path.exists(config.TEMP_DIR):
        shutil.rmtree(config.TEMP_DIR)
    os.makedirs(config.TEMP_DIR, exist_ok=True)


def run_pipeline(pdf_path: str, output_path: str = None, keep_temp: bool = False):
    """Exécute le pipeline complet de génération de vidéo manga recap.

    Args:
        pdf_path: Chemin vers le fichier PDF manga
        output_path: Chemin de sortie (optionnel)
        keep_temp: Garder les fichiers temporaires
    """
    start_time = time.time()

    # Vérifications
    if not os.path.exists(pdf_path):
        print(f"Erreur : fichier '{pdf_path}' introuvable.")
        sys.exit(1)

    if not config.GEMINI_API_KEY:
        print("Erreur : GEMINI_API_KEY non définie.")
        print("  export GEMINI_API_KEY='ta-clé-api'")
        sys.exit(1)

    if output_path is None:
        name = os.path.splitext(os.path.basename(pdf_path))[0]
        output_path = os.path.join(config.OUTPUT_DIR, f"{name}_recap.mp4")

    print("=" * 60)
    print("  MANGA RECAP VIDEO GENERATOR")
    print("=" * 60)
    print(f"  Input  : {pdf_path}")
    print(f"  Output : {output_path}")
    print(f"  Format : {config.VIDEO_WIDTH}x{config.VIDEO_HEIGHT}")
    print("=" * 60)

    # Étape 1 : PDF → Images
    print("\n[1/4] EXTRACTION DES PAGES")
    clean_temp()
    image_paths = extract_pages(pdf_path)

    # Étape 2 : Images → Script narratif (Gemini Vision)
    print("\n[2/4] GÉNÉRATION DU SCRIPT NARRATIF")
    segments = generate_script(image_paths)

    # Étape 3 : Script → Audio (Kokoro TTS)
    print("\n[3/4] GÉNÉRATION DE L'AUDIO")
    segments = generate_audio_segments(segments)

    # Étape 4 : Images + Audio → Vidéo
    print("\n[4/4] ASSEMBLAGE DE LA VIDÉO")
    video_path = build_video(segments, image_paths, output_path)

    # Nettoyage
    if not keep_temp:
        print("\n[CLEANUP] Suppression des fichiers temporaires...")
        shutil.rmtree(config.TEMP_DIR, ignore_errors=True)

    elapsed = time.time() - start_time
    minutes = int(elapsed // 60)
    seconds = int(elapsed % 60)

    print("\n" + "=" * 60)
    print(f"  TERMINÉ en {minutes}m{seconds}s")
    print(f"  Vidéo : {video_path}")
    print("=" * 60)

    return video_path


def main():
    parser = argparse.ArgumentParser(
        description="Génère automatiquement une vidéo manga recap depuis un PDF."
    )
    parser.add_argument("pdf", help="Chemin vers le fichier PDF manga")
    parser.add_argument("--output", "-o", help="Chemin de sortie de la vidéo")
    parser.add_argument("--keep-temp", action="store_true",
                        help="Garder les fichiers temporaires (debug)")

    args = parser.parse_args()
    run_pipeline(args.pdf, args.output, args.keep_temp)


if __name__ == "__main__":
    main()
