import pytest

from ragf.blocs import niveau_titre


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
    ("  14.3 Titre avec espaces  ", 2)
])
def test_niveau_titre(titre, attendu):
    assert niveau_titre(titre) == attendu