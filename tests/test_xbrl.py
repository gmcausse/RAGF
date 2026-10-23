"""Tests des fonctions de transformation des faits XBRL (src/ragf/xbrl.py)."""
import json

import pandas as pd

from ragf.xbrl import aplatir, charger, exercice, type_periode


# --- Données de test ----------------------------------------------------------

def fait(concept, valeur, periode, unite="iso4217:EUR", decimals=-6, **axes):
    """Fabrique un fait au format xBRL-JSON (comme dans les vrais fichiers).

    Les axes éventuels sont passés en arguments nommés, ex. SegmentsAxis="A".
    """
    dimensions = {"concept": concept, "entity": "scheme:TEST", "period": periode}
    if unite is not None:
        dimensions["unit"] = unite
    dimensions.update(axes)
    f = {"value": valeur, "dimensions": dimensions}
    if decimals is not None:
        f["decimals"] = decimals
    return f


DUREE_2024 = "2024-01-01T00:00:00/2025-01-01T00:00:00"
INSTANT_FIN_2024 = "2025-01-01T00:00:00"


# --- exercice() ---------------------------------------------------------------

def test_exercice_duree():
    # une durée sur l'année 2024 = exercice 2024 (fin exclusive)
    assert exercice(DUREE_2024) == 2024


def test_exercice_instant_1er_janvier():
    # minuit le 1er janvier 2025 = bilan au 31/12/2024
    assert exercice(INSTANT_FIN_2024) == 2024


def test_exercice_periode_absente():
    # certains faits xbrl:note n'ont pas de période
    assert exercice(None) is None


# --- type_periode() -----------------------------------------------------------

def test_type_periode_duree():
    assert type_periode(DUREE_2024) == "duree"


def test_type_periode_instant():
    assert type_periode(INSTANT_FIN_2024) == "instant"


def test_type_periode_absente():
    assert type_periode(None) is None


# --- aplatir() ----------------------------------------------------------------

def test_aplatir_total_sans_axe():
    # un total n'a pas d'axe : la vue faits repose sur axes IS NULL
    df = aplatir({"f1": fait("ifrs-full:Revenue", "100", DUREE_2024)})
    assert df.loc[0, "axes"] is None


def test_aplatir_axes_ordre_indifferent():
    # mêmes axes écrits dans un ordre différent -> même texte (sort_keys),
    # sinon le dédoublonnage verrait deux faits différents
    f1 = fait("ifrs-full:Equity", "1", DUREE_2024, SegmentsAxis="A", ComponentsAxis="B")
    f2 = fait("ifrs-full:Equity", "1", DUREE_2024, ComponentsAxis="B", SegmentsAxis="A")
    df = aplatir({"f1": f1, "f2": f2})
    assert df.loc[0, "axes"] == df.loc[1, "axes"]


def test_aplatir_chaque_fait_garde_son_montant():
    # garde-fou contre le bug de la variable de boucle (même montant partout)
    faits = {
        "f1": fait("ifrs-full:Revenue", "100", DUREE_2024),
        "f2": fait("ifrs-full:Assets", "250", INSTANT_FIN_2024),
    }
    df = aplatir(faits)
    assert df["montant"].tolist() == [100.0, 250.0]


def test_aplatir_fait_textuel_sans_montant():
    # un bloc de texte HTML n'a pas de montant numérique
    df = aplatir({"f1": fait("xbrl:note", "<div>texte</div>", DUREE_2024, unite=None, decimals=None)})
    assert pd.isna(df.loc[0, "montant"])


# --- charger() ----------------------------------------------------------------

def test_charger(tmp_path):
    # tmp_path : dossier temporaire fourni par pytest, supprimé après le test
    chemin = tmp_path / "esef.json"
    faits = {
        "f1": fait("ifrs-full:Revenue", "100", DUREE_2024),
        "f2": fait("xbrl:note", "<div>texte</div>", DUREE_2024, unite=None, decimals=None),
    }
    chemin.write_text(json.dumps({"documentInfo": {}, "facts": faits}), encoding="utf-8")

    df = charger(chemin, "acme", 2024)

    assert len(df) == 1                          # le fait textuel est écarté
    ligne = df.iloc[0]
    assert ligne["entreprise"] == "acme"
    assert ligne["annee_rapport"] == 2024
    assert ligne["exercice"] == 2024
    assert ligne["type_periode"] == "duree"
