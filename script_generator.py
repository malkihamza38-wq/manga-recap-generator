"""Étape 2 : Gemini Vision analyse les images manga et génère un script narratif."""

import base64
import json
import os
from google import genai
from google.genai import types
import config


def _encode_image(image_path: str) -> types.Part:
    """Encode une image en Part pour l'API Gemini."""
    with open(image_path, "rb") as f:
        data = f.read()
    return types.Part.from_bytes(data=data, mime_type="image/jpeg")


def generate_script(image_paths: list[str]) -> list[dict]:
    """Analyse toutes les images et génère un script narratif complet.

    Envoie toutes les images en un seul appel pour que Gemini
    comprenne l'histoire dans son ensemble.

    Returns:
        Liste de segments : [{"page": 0, "narration": "..."}, ...]
    """
    client = genai.Client(api_key=config.GEMINI_API_KEY)

    # Construire le prompt avec toutes les images
    parts = []
    parts.append(types.Part.from_text(text=f"""{config.NARRATION_STYLE}

Tu reçois {len(image_paths)} pages de manga dans l'ordre.
Analyse CHAQUE page et génère une narration pour chacune.

IMPORTANT :
- Réponds en {config.NARRATION_LANGUAGE}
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
        parts.append(_encode_image(path))

    print(f"[SCRIPT] Envoi de {len(image_paths)} images à Gemini Vision...")

    response = client.models.generate_content(
        model=config.GEMINI_MODEL,
        contents=[types.Content(role="user", parts=parts)],
        config=types.GenerateContentConfig(
            temperature=0.8,
            max_output_tokens=65536,
        ),
    )

    # Parser le JSON de la réponse
    text = response.text.strip()
    # Nettoyer si Gemini entoure de ```json
    if text.startswith("```"):
        text = text.split("\n", 1)[1]
        text = text.rsplit("```", 1)[0]

    segments = json.loads(text)
    print(f"[SCRIPT] {len(segments)} segments narratifs générés.")

    # Sauvegarder le script
    script_path = os.path.join(config.TEMP_DIR, "script.json")
    with open(script_path, "w", encoding="utf-8") as f:
        json.dump(segments, f, ensure_ascii=False, indent=2)
    print(f"[SCRIPT] Script sauvegardé dans {script_path}")

    return segments


def generate_script_batched(image_paths: list[str], batch_size: int = 10) -> list[dict]:
    """Version par lots pour les longs mangas (> 20 pages).

    Évite de dépasser les limites de tokens de Gemini.
    """
    all_segments = []

    for start in range(0, len(image_paths), batch_size):
        batch = image_paths[start:start + batch_size]
        print(f"\n[SCRIPT] Lot {start // batch_size + 1} : pages {start+1}-{start+len(batch)}")

        client = genai.Client(api_key=config.GEMINI_API_KEY)

        parts = []

        context = ""
        if all_segments:
            # Donner le contexte des pages précédentes
            last_narrations = [s["narration"] for s in all_segments[-3:]]
            context = f"\nContexte des pages précédentes :\n" + "\n".join(last_narrations) + "\n"

        parts.append(types.Part.from_text(text=f"""{config.NARRATION_STYLE}
{context}
Tu reçois {len(batch)} pages de manga (pages {start+1} à {start+len(batch)}).
Analyse CHAQUE page et génère une narration pour chacune.

Réponds en {config.NARRATION_LANGUAGE}.
Chaque narration = 2-4 phrases max. Ton dramatique.

Réponds UNIQUEMENT en JSON :
[
  {{"page": {start}, "narration": "..."}},
  ...
]
"""))

        for i, path in enumerate(batch):
            parts.append(types.Part.from_text(text=f"--- Page {start + i + 1} ---"))
            parts.append(_encode_image(path))

        response = client.models.generate_content(
            model=config.GEMINI_MODEL,
            contents=[types.Content(role="user", parts=parts)],
            config=types.GenerateContentConfig(
                temperature=0.8,
                max_output_tokens=4096,
            ),
        )

        text = response.text.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[1]
            text = text.rsplit("```", 1)[0]

        batch_segments = json.loads(text)
        all_segments.extend(batch_segments)

    # Sauvegarder
    script_path = os.path.join(config.TEMP_DIR, "script.json")
    with open(script_path, "w", encoding="utf-8") as f:
        json.dump(all_segments, f, ensure_ascii=False, indent=2)

    print(f"\n[SCRIPT] Total : {len(all_segments)} segments générés.")
    return all_segments


if __name__ == "__main__":
    import sys
    import glob

    images = sorted(glob.glob(os.path.join(config.TEMP_DIR, "page_*.jpg")))
    if not images:
        print("Aucune image trouvée. Lance d'abord pdf_extractor.py")
        sys.exit(1)

    if len(images) > 20:
        segments = generate_script_batched(images)
    else:
        segments = generate_script(images)

    for s in segments:
        print(f"\nPage {s['page']+1}: {s['narration']}")
