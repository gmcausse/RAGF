"""Tests de la construction de la base DuckDB (src/ragf/load_duckdb.py)."""
import json

import duckdb

from ragf.load_duckdb import construire_base

DUREE_2023 = "2023-01-01T00:00:00/2024-01-01T00:00:00"
DUREE_2024 = "2024-01-01T00:00:00/2025-01-01T00:00:00"


def fait(concept, valeur, periode, **axes):
    dimensions = {"concept": concept, "entity": "scheme:TEST", "period": periode,
                  "unit": "iso4217:EUR", **axes}
    return {"value": valeur, "decimals": -6, "dimensions": dimensions}


def ecrire_rapport(raw, entreprise, annee, faits):
    """Écrit un faux esef.json dans raw/<entreprise>/<annee>/, comme les vrais fichiers."""
    dossier = raw / entreprise / str(annee)
    dossier.mkdir(parents=True)
    contenu = {"documentInfo": {}, "facts": dict(enumerate(faits))}
    (dossier / "esef.json").write_text(json.dumps(contenu), encoding="utf-8")


def construire_jeu_de_test(tmp_path):
    """Deux rapports d'une entreprise fictive :
    - rapport 2023 : CA 2023 = 100
    - rapport 2024 : CA 2024 = 120, CA 2023 retraité = 110, et une ventilation du CA 2024 (secteur A = 50)
    """
    raw = tmp_path / "raw"
    ecrire_rapport(raw, "acme", 2023, [fait("ifrs-full:Revenue", "100", DUREE_2023)])
    ecrire_rapport(raw, "acme", 2024, [
        fait("ifrs-full:Revenue", "120", DUREE_2024),
        fait("ifrs-full:Revenue", "110", DUREE_2023),
        fait("ifrs-full:Revenue", "50", DUREE_2024, SegmentsAxis="A"),
    ])
    chemin_db = tmp_path / "test.duckdb"
    construire_base(raw, chemin_db)
    return chemin_db


def test_faits_bruts_garde_toutes_les_versions(tmp_path):
    chemin_db = construire_jeu_de_test(tmp_path)
    with duckdb.connect(str(chemin_db)) as con:
        assert con.execute("SELECT COUNT(*) FROM faits_bruts").fetchone()[0] == 4


def test_vue_faits_garde_le_rapport_le_plus_recent(tmp_path):
    # le CA 2023 existe dans les deux rapports : on doit garder la valeur retraitée (110, rapport 2024)
    chemin_db = construire_jeu_de_test(tmp_path)
    with duckdb.connect(str(chemin_db)) as con:
        lignes = con.execute("""
            SELECT montant, annee_rapport
            FROM faits
            WHERE concept = 'ifrs-full:Revenue' AND exercice = 2023 AND axes IS NULL
        """).fetchall()
    assert lignes == [(110.0, 2024)]


def test_vue_faits_distingue_total_et_ventilation(tmp_path):
    # le CA 2024 total et le CA 2024 du secteur A sont deux faits différents
    chemin_db = construire_jeu_de_test(tmp_path)
    with duckdb.connect(str(chemin_db)) as con:
        nb = con.execute("""
            SELECT COUNT(*) FROM faits
            WHERE concept = 'ifrs-full:Revenue' AND exercice = 2024
        """).fetchone()[0]
    assert nb == 2


def test_construire_base_peut_etre_relancee(tmp_path):
    # deux constructions de suite ne doivent ni planter ni dupliquer les lignes
    chemin_db = construire_jeu_de_test(tmp_path)
    construire_base(tmp_path / "raw", chemin_db)
    with duckdb.connect(str(chemin_db)) as con:
        assert con.execute("SELECT COUNT(*) FROM faits_bruts").fetchone()[0] == 4
        assert con.execute("SELECT COUNT(*) FROM faits").fetchone()[0] == 3
