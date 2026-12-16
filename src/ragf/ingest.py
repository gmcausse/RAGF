"""Pipeline d'ingestion : reconstruit la base DuckDB des faits XBRL, les blocs JSONL des DEU
et leurs chunks, pour trois découpages :
    naif_<taille>_<recouvrement>   fenêtres glissantes de taille fixe (baseline)
    struct_<taille>                découpage par structure (sections, tableaux entiers)
    struct_<taille>_titres         idem, avec le titre de contexte en tête de chaque chunk

Usage, depuis la racine du dépôt (venv activé) :
    python -m ragf.ingest
    python -m ragf.ingest --taille 500 --recouvrement 50   (autre configuration de chunks)

Un dossier de chunks déjà construit n'est jamais réécrit : ses chunks correspondent à des embeddings
et à une collection Qdrant. Pour le reconstruire, le supprimer (puis recalculer embeddings et index).

Prérequis : les DEU déjà convertis par Docling (scripts/convert_deu.py, environ 1 h,
à ne relancer que si les PDF changent).
"""
import argparse
import time
from pathlib import Path

import duckdb

from ragf.blocs import construire_blocs
from ragf.chunks import construire_tous_chunks, construire_tous_chunks_structures
from ragf.load_duckdb import construire_base


def rapport_qualite_base(chemin_db):
    """Affiche le nombre de faits par entreprise dans la table brute et dans la vue dédoublonnée."""
    with duckdb.connect(str(chemin_db), read_only=True) as con:
        print(con.execute("""
            SELECT entreprise,
                   COUNT(*) AS faits_bruts,
                   (SELECT COUNT(*) FROM faits f WHERE f.entreprise = b.entreprise) AS faits
            FROM faits_bruts b
            GROUP BY entreprise
            ORDER BY entreprise
        """).df().to_string(index=False))


def rapport_qualite_blocs(resultats):
    """Affiche quelques indicateurs par DEU pour repérer une extraction anormale
    (ex. une nouvelle entreprise dont les titres ne seraient pas reconnus)."""
    print(f"{'DEU':<22}{'blocs':>7}{'tableaux':>10}{'sans section':>14}{'sections':>10}")
    for nom, blocs in resultats.items():
        n = len(blocs)
        tableaux = sum(b["type"] == "tableau" for b in blocs)
        sans_section = sum(b["section"] == "" for b in blocs)
        sections = len({b["section"] for b in blocs})
        print(f"{nom:<22}{n:>7}{tableaux:>10}{sans_section / n:>14.0%}{sections:>10}")


def rapport_qualite_chunks(resultats):
    """Affiche quelques indicateurs par DEU sur les chunks produits."""
    print(f"{'DEU':<22}{'chunks':>7}{'mots moy.':>11}{'multi-sections':>16}{'pages moy.':>12}")
    for nom, chunks in resultats.items():
        n = len(chunks)
        mots = sum(len(c["texte"].split()) for c in chunks) / n
        multi = sum(len(c["sections"]) > 1 for c in chunks)
        pages = sum(c["page_fin"] - c["page_debut"] + 1 for c in chunks) / n
        print(f"{nom:<22}{n:>7}{mots:>11.0f}{multi / n:>16.0%}{pages:>12.1f}")
    print(f"Total : {sum(len(c) for c in resultats.values())} chunks")


def construire_si_absent(dossier, construire):
    """Lance construire(dossier) sauf si le dossier contient déjà des chunks (liés à des embeddings)."""
    if dossier.exists() and any(dossier.glob("*.jsonl")):
        print(f"{dossier} existe déjà : non reconstruit (le supprimer pour le reconstruire, "
              f"puis recalculer ses embeddings et son index).")
        return
    rapport_qualite_chunks(construire(dossier))


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--raw", type=Path, default=Path("data/raw"))
    parser.add_argument("--docling", type=Path, default=Path("data/interim/docling"))
    parser.add_argument("--blocs", type=Path, default=Path("data/interim/blocs"))
    parser.add_argument("--db", type=Path, default=Path("data/processed/ragf.duckdb"))
    parser.add_argument("--chunks", type=Path, default=Path("data/interim/chunks"))
    parser.add_argument("--taille", type=int, default=350, help="taille d'un chunk, en mots")
    parser.add_argument("--recouvrement", type=int, default=35, help="mots partagés entre deux chunks")
    args = parser.parse_args()

    t0 = time.time()
    print("1/3 Base DuckDB des faits XBRL")
    construire_base(args.raw, args.db)
    rapport_qualite_base(args.db)

    print("\n2/3 Blocs JSONL des DEU")
    resultats = construire_blocs(args.docling, args.blocs)
    rapport_qualite_blocs(resultats)

    # Un dossier par configuration : plusieurs découpages coexistent (tableau d'ablation)
    decoupages = {
        f"naif_{args.taille}_{args.recouvrement}":
            lambda d: construire_tous_chunks(args.blocs, d, args.taille, args.recouvrement),
        f"struct_{args.taille}":
            lambda d: construire_tous_chunks_structures(args.blocs, d, args.taille, args.recouvrement, False),
        f"struct_{args.taille}_titres":
            lambda d: construire_tous_chunks_structures(args.blocs, d, args.taille, args.recouvrement, True),
    }
    for nom, construire in decoupages.items():
        print(f"\n3/3 Chunks {nom}")
        construire_si_absent(args.chunks / nom, construire)

    print(f"\nTerminé en {time.time() - t0:.0f} s.")


if __name__ == "__main__":
    main()
