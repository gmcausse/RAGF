"""Lecture et écriture de fichiers JSONL (un objet JSON par ligne).

Module à part, sans dépendance lourde : blocs.py, chunks.py et les étapes suivantes
(embeddings, recherche) peuvent l'importer sans charger Docling.
"""
import json
from pathlib import Path


def ecrire_jsonl(objets, chemin):
    """Écrit une liste de dictionnaires dans un fichier JSONL.

    Écriture dans un fichier temporaire puis renommage : un arrêt en cours d'écriture
    ne laisse jamais un fichier à moitié écrit.
    """
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    tmp = chemin.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        for objet in objets:
            f.write(json.dumps(objet, ensure_ascii=False) + "\n")
    tmp.replace(chemin)


def lire_jsonl(chemin) -> list[dict]:
    """Lit un fichier JSONL et renvoie la liste de ses objets (lignes vides ignorées)."""
    with open(chemin, encoding="utf-8") as f:
        return [json.loads(ligne) for ligne in f if ligne.strip()]
