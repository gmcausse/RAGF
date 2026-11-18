from ragf.ask import decrire_source, lignes_sources

PASSAGES = [
    {"entreprise": "engie", "annee_rapport": 2024, "page_debut": 12, "page_fin": 12, "texte": "La dette nette baisse."},
    {"entreprise": "lvmh", "annee_rapport": 2023, "page_debut": 7, "page_fin": 8, "texte": "Les ventes progressent."},
]


def test_decrire_source():
    assert decrire_source(1, PASSAGES[0]) == "[1] engie, DEU 2024, p. 12 : « La dette nette baisse.… »"
    assert "p. 7-8" in decrire_source(2, PASSAGES[1])  # chunk sur deux pages


def test_lignes_sources_ordre_des_citations_et_numeros_invalides():
    lignes, invalides = lignes_sources(PASSAGES, [2, 1, 7, 0])
    assert [l[:3] for l in lignes] == ["[2]", "[1]"]  # ordre des citations, [1] = premier passage
    assert invalides == [7, 0]                         # citations vers des passages inexistants
