from pathlib import Path

import duckdb
import pandas as pd

from ragf.xbrl import charger


def charger_tous(raw: Path):
    """Charge tous les xBRL-JSON de raw/<entreprise>/<annee>/esef.json en un seul DataFrame.

    L'entreprise et l'année du rapport sont lues dans le chemin de chaque fichier ;
    l'exercice de chaque fait, lui, est calculé par charger() depuis sa période.
    """
    morceaux = []
    for chemin in sorted(raw.glob("*/*/esef.json")):
        entreprise, annee = chemin.parent.parent.name, int(chemin.parent.name)
        morceaux.append(charger(chemin, entreprise, annee))
    return pd.concat(morceaux, ignore_index=True)


def construire_base(raw, chemin_db):
    """Construit la base DuckDB des faits XBRL à partir des xBRL-JSON de raw/.

    La base est reconstruite de zéro à chaque appel (l'ancien fichier est supprimé).
    - table faits_bruts : toutes les versions de chaque fait, un rapport par ligne ;
    - vue faits : pour chaque fait (entreprise, concept, periode, axes),
      seulement la version du rapport le plus récent.
    """
    tout = charger_tous(raw)
    Path(chemin_db).unlink(missing_ok=True)

    # Le bloc with ferme la connexion même en cas d'erreur.
    with duckdb.connect(str(chemin_db)) as con:
        con.execute("""
            CREATE TABLE faits_bruts AS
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
            FROM tout
        """)

        con.execute("""
            CREATE VIEW faits AS
            SELECT *
            FROM faits_bruts
            QUALIFY ROW_NUMBER() OVER (
                PARTITION BY entreprise, concept, periode, axes
                ORDER BY annee_rapport DESC
            ) = 1
        """)
