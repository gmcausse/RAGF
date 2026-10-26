import pytest

from ragf.blocs import empiler, nettoyer, niveau_titre, retirer_controles


@pytest.mark.parametrize("titre, attendu", [
    ("14.3.1 Détail", 3),
    ("2.1. Indépendance", 2),
    ("14.1.1.3Prêts", 4),
    ("1. VINS ", 1),
    ("NOTE 14 ENDETTEMENT", 1),
    ("Note 1 Principes", 1),
    ("48 Mt CO2", None),
    ("DESCRIPTION", None),
    ("3Prêts", None),
    ("  14.3 Titre avec espaces  ", 2),
])
def test_niveau_titre(titre, attendu):
    assert niveau_titre(titre) == attendu


def test_empiler():
    pile = []
    for niveau, titre in [(1, "NOTE 14"), (2, "14.3"), (3, "14.3.1"), (2, "14.4")]:
        empiler(pile, niveau, titre)
    assert pile == [(1, "NOTE 14"), (2, "14.4")]


def test_nettoyer():
    # caractère de contrôle (LVMH), espaces doubles, retour à la ligne, espace final
    assert nettoyer("2.1.1 \x07Évolution  du\nportefeuille ") == "2.1.1 Évolution du portefeuille"


def test_retirer_controles_garde_les_lignes_d_un_tableau():
    tableau = "| A | B |\n|---|---|\n| 1 \x07| 2 |"
    assert retirer_controles(tableau) == "| A | B |\n|---|---|\n| 1 | 2 |"
