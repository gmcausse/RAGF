from pathlib import Path
from ragf.xbrl import charger
import pandas as pd
import duckdb


def charger_tous(raw: Path):
    """Charge tous les xBRL-JSON de raw/<entreprise>/<annee>/esef.json en un seul DataFrame.

    L'entreprise et l'année du rapport sont lues dans le chemin de chaque fichier ;
    l'exercice de chaque fait, lui, est calculé par charger() depuis sa période.
    """
    liste = []
    for chemin in sorted(raw.glob("*/*/esef.json")):
        entreprise, annee = chemin.parent.parent.name, int(chemin.parent.name)

        liste.append(charger(chemin, entreprise, annee))
    df = pd.concat(liste, ignore_index=True)
    return df


def construire_base(raw, chemin_db):
    """Construit la base DuckDB des faits XBRL à partir des xBRL-JSON de raw/.

    Crée (ou recrée) la table faits_bruts, qui garde toutes les versions de chaque fait,
    un rapport par ligne. Le fichier chemin_db est créé s'il n'existe pas.
    """
    tout = charger_tous(raw)
    con = duckdb.connect(chemin_db)

    con.execute("""
                CREATE OR REPLACE TABLE faits_bruts AS 
                SELECT 
                    entreprise,
                    concept,
                    exercice,
                    type_periode,
                    axes,
                    montant,
                    unite,
                    CAST(decimals AS INTEGER) AS decimals,
                    periode,
                    annee_rapport
                FROM tout""")
    
    con.execute("""
                CREATE OR REPLACE VIEW faits AS
                SELECT *
                FROM faits_bruts
                QUALIFY ROW_NUMBER() OVER (
                    PARTITION BY entreprise, concept, periode, axes
                    ORDER by annee_rapport DESC
                ) = 1
                """)

    con.close()