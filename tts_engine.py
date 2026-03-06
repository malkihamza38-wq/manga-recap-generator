"""Étape 3 : Kokoro TTS génère l'audio pour chaque segment narratif."""

import os
import soundfile as sf
import numpy as np
import config


def _get_pipeline():
    """Initialise le pipeline Kokoro TTS (chargé une seule fois)."""
    from kokoro import KPipeline
    pipeline = KPipeline(lang_code=config.NARRATION_LANGUAGE[0:1])  # 'f' pour français
    return pipeline


def generate_audio_segments(segments: list[dict]) -> list[dict]:
    """Génère un fichier audio pour chaque segment narratif.

    Args:
        segments: Liste de {"page": int, "narration": str}

    Returns:
        segments enrichis avec "audio_path" et "duration"
    """
    os.makedirs(config.TEMP_DIR, exist_ok=True)

    print("[TTS] Chargement de Kokoro TTS...")
    pipeline = _get_pipeline()

    for i, seg in enumerate(segments):
        text = seg["narration"]
        audio_path = os.path.join(config.TEMP_DIR, f"audio_{i:04d}.wav")

        print(f"[TTS] Segment {i+1}/{len(segments)} : {text[:50]}...")

        # Générer l'audio avec Kokoro
        samples_list = []
        for result in pipeline(text, voice=config.TTS_VOICE, speed=config.TTS_SPEED):
            if result.audio is not None:
                samples_list.append(result.audio.numpy())

        if samples_list:
            audio_data = np.concatenate(samples_list)
            sf.write(audio_path, audio_data, 24000)

            duration = len(audio_data) / 24000
            seg["audio_path"] = audio_path
            seg["duration"] = duration
            print(f"  → {duration:.1f}s sauvegardé")
        else:
            print(f"  ⚠ Pas d'audio généré pour le segment {i}")
            seg["audio_path"] = None
            seg["duration"] = 3.0  # Durée par défaut

    total_duration = sum(s["duration"] for s in segments)
    print(f"\n[TTS] Audio total : {total_duration:.1f}s ({len(segments)} segments)")

    return segments


if __name__ == "__main__":
    import json

    script_path = os.path.join(config.TEMP_DIR, "script.json")
    if not os.path.exists(script_path):
        print("Aucun script trouvé. Lance d'abord script_generator.py")
        exit(1)

    with open(script_path, "r", encoding="utf-8") as f:
        segments = json.load(f)

    segments = generate_audio_segments(segments)

    for s in segments:
        print(f"Page {s['page']}: {s['duration']:.1f}s → {s.get('audio_path', 'N/A')}")
