"""Configuration centrale du projet."""

import os

# === API Keys ===
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")

# === AI Provider ===
# "gemini" pour Google Gemini (nécessite API key)
# "ollama" pour Ollama local (gratuit, illimité)
AI_PROVIDER = os.environ.get("AI_PROVIDER", "ollama")

# === Ollama ===
OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "llama3.2-vision")

# === Dossiers ===
INPUT_DIR = os.path.join(os.path.dirname(__file__), "input")
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "output")
TEMP_DIR = os.path.join(os.path.dirname(__file__), "temp")

# === PDF Extraction ===
DPI = 200  # Résolution des images extraites

# === Gemini Vision ===
GEMINI_MODEL = "gemini-2.0-flash"
NARRATION_LANGUAGE = "fr"  # Langue du script narratif
NARRATION_STYLE = """Tu es un narrateur dramatique de vidéos manga recap sur YouTube.
Tu analyses les images de manga et tu crées une narration captivante.
- Utilise un ton dramatique et engageant
- Décris l'action, les émotions, les rebondissements
- Fais des phrases courtes et percutantes
- Ne décris pas les bulles de texte mot à mot, raconte l'histoire
- Chaque segment doit durer entre 10 et 30 secondes à la lecture"""

# === TTS ===
TTS_VOICE = "ff_siwis"  # Voix française Kokoro
TTS_SPEED = 1.0

# === Vidéo ===
VIDEO_WIDTH = 1080
VIDEO_HEIGHT = 1920  # Format vertical (YouTube Shorts / TikTok)
VIDEO_FPS = 24
FADE_DURATION = 0.3  # Fondu entre images (secondes)
