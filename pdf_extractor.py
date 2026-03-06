"""Étape 1 : Extraire les pages d'un PDF manga en images."""

import os
from pdf2image import convert_from_path
import config


def extract_pages(pdf_path: str, output_dir: str = None) -> list[str]:
    """Convertit un PDF en images individuelles.

    Sauvegarde les images originales sans redimensionnement.
    Le video_builder gère le redimensionnement + fond flou via FFmpeg.

    Returns:
        Liste des chemins d'images générées, triées par page.
    """
    if output_dir is None:
        output_dir = config.TEMP_DIR

    os.makedirs(output_dir, exist_ok=True)

    print(f"[PDF] Extraction de {pdf_path} en images (DPI={config.DPI})...")
    pages = convert_from_path(pdf_path, dpi=config.DPI)

    image_paths = []
    for i, page in enumerate(pages):
        path = os.path.join(output_dir, f"page_{i:04d}.jpg")
        page.save(path, "JPEG", quality=92)
        image_paths.append(path)
        print(f"  → Page {i+1}/{len(pages)} sauvegardée")

    print(f"[PDF] {len(image_paths)} pages extraites.")
    return image_paths


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("Usage: python pdf_extractor.py <fichier.pdf>")
        sys.exit(1)
    paths = extract_pages(sys.argv[1])
    print(f"\nImages générées : {paths}")
