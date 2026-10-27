"""Pipeline d'ingestion : reconstruit la base DuckDB des faits XBRL et les blocs JSONL des DEU.

Usage, depuis la racine du dépôt (venv activé) :
    python -m ragf.ingest

Prérequis : les DEU déjà convertis par Docling (scripts/convert_deu.py, environ 1 h,
à ne relancer que si les PDF changent).
"""
import argparse
import time
from pathlib import Path

import duckdb

from ragf.blocs import construire_blocs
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


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--raw", type=Path, default=Path("data/raw"))
    parser.add_argument("--docling", type=Path, default=Path("data/interim/docling"))
    parser.add_argument("--blocs", type=Path, default=Path("data/interim/blocs"))
    parser.add_argument("--db", type=Path, default=Path("data/processed/ragf.duckdb"))
    args = parser.parse_args()

    t0 = time.time()
    print("1/2 Base DuckDB des faits XBRL")
    construire_base(args.raw, args.db)
    rapport_qualite_base(args.db)

    print("\n2/2 Blocs JSONL des DEU")
    resultats = construire_blocs(args.docling, args.blocs)
    rapport_qualite_blocs(resultats)

    print(f"\nTerminé en {time.time() - t0:.0f} s.")


if __name__ == "__main__":
    main()
