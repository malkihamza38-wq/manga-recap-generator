"""Étape 2 : Analyse les images manga et génère un script narratif."""

import base64
import json
import os
import requests
import config


# ============================================================
# OLLAMA PROVIDER
# ============================================================

def _call_ollama(prompt: str, image_paths: list[str] = None) -> str:
    """Appelle Ollama API locale avec support vision."""
    payload = {
        "model": config.OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False,
    }

    if image_paths:
        images_b64 = []
        for path in image_paths:
            with open(path, "rb") as f:
                images_b64.append(base64.b64encode(f.read()).decode())
        payload["images"] = images_b64

    response = requests.post(
        f"{config.OLLAMA_BASE_URL}/api/generate",
        json=payload,
        timeout=300,
    )
    response.raise_for_status()
    return response.json()["response"]


# ============================================================
# GEMINI PROVIDER
# ============================================================

def _call_gemini(prompt_text: str, image_paths: list[str] = None) -> str:
    """Appelle l'API Gemini avec support vision."""
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=config.GEMINI_API_KEY)

    parts = [types.Part.from_text(text=prompt_text)]

    if image_paths:
        for i, path in enumerate(image_paths):
            parts.append(types.Part.from_text(text=f"--- Page {i + 1} ---"))
            with open(path, "rb") as f:
                data = f.read()
            parts.append(types.Part.from_bytes(data=data, mime_type="image/jpeg"))

    response = client.models.generate_content(
        model=config.GEMINI_MODEL,
        contents=[types.Content(role="user", parts=parts)],
        config=types.GenerateContentConfig(
            temperature=0.8,
            max_output_tokens=65536,
        ),
    )
    return response.text


# ============================================================
# UNIFIED CALL
# ============================================================

def _call_ai(prompt: str, image_paths: list[str] = None) -> str:
    """Appelle le provider AI configuré (ollama ou gemini)."""
    if config.AI_PROVIDER == "ollama":
        return _call_ollama(prompt, image_paths)
    else:
        return _call_gemini(prompt, image_paths)


def _parse_json_response(text: str) -> list[dict]:
    """Parse la réponse JSON, même si entourée de ```json."""
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1]
        text = text.rsplit("```", 1)[0]

    # Trouver le JSON array dans la réponse
    start = text.find("[")
    end = text.rfind("]") + 1
    if start >= 0 and end > start:
        return json.loads(text[start:end])

    return json.loads(text)


# ============================================================
# SCRIPT GENERATION
# ============================================================

def generate_script(image_paths: list[str]) -> list[dict]:
    """Analyse toutes les images et génère un script narratif complet.

    Envoie toutes les images en un seul appel pour que le modèle
    comprenne l'histoire dans son ensemble.

    Returns:
        Liste de segments : [{"page": 0, "narration": "..."}, ...]
    """
    prompt = f"""{config.NARRATION_STYLE}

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
"""

    print(f"[SCRIPT] Envoi de {len(image_paths)} images à {config.AI_PROVIDER}...")

    response_text = _call_ai(prompt, image_paths)
    segments = _parse_json_response(response_text)

    print(f"[SCRIPT] {len(segments)} segments narratifs générés.")

    # Sauvegarder le script
    script_path = os.path.join(config.TEMP_DIR, "script.json")
    with open(script_path, "w", encoding="utf-8") as f:
        json.dump(segments, f, ensure_ascii=False, indent=2)
    print(f"[SCRIPT] Script sauvegardé dans {script_path}")

    return segments


def generate_script_batched(image_paths: list[str], batch_size: int = 10) -> list[dict]:
    """Version par lots pour les longs mangas (> 20 pages).

    Évite de dépasser les limites de tokens.
    """
    # Ollama avec llama3.2-vision supporte 1 image à la fois
    # On réduit le batch_size pour Ollama
    if config.AI_PROVIDER == "ollama":
        batch_size = min(batch_size, 1)

    all_segments = []

    for start in range(0, len(image_paths), batch_size):
        batch = image_paths[start:start + batch_size]
        print(f"\n[SCRIPT] Lot {start // batch_size + 1} : pages {start + 1}-{start + len(batch)}")

        context = ""
        if all_segments:
            last_narrations = [s["narration"] for s in all_segments[-3:]]
            context = f"\nContexte des pages précédentes :\n" + "\n".join(last_narrations) + "\n"

        prompt = f"""{config.NARRATION_STYLE}
{context}
Tu reçois {len(batch)} pages de manga (pages {start + 1} à {start + len(batch)}).
Analyse CHAQUE page et génère une narration pour chacune.

Réponds en {config.NARRATION_LANGUAGE}.
Chaque narration = 2-4 phrases max. Ton dramatique.

Réponds UNIQUEMENT en JSON :
[
  {{"page": {start}, "narration": "..."}},
  ...
]
"""

        response_text = _call_ai(prompt, batch)
        batch_segments = _parse_json_response(response_text)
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
        print(f"\nPage {s['page'] + 1}: {s['narration']}")
