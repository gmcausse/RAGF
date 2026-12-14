"""Cahier des charges de extraire_filtres : chaque cas est une règle à respecter."""
import pytest

from ragf.filtres import extraire_filtres

CAS = [
    # (question, entreprises attendues, années de rapport attendues)
    pytest.param("Quel est le montant des produits des ventes de TotalEnergies pour l'exercice 2024 ?",
                 {"totalenergies"}, {2024, 2025}, id="exercice N -> N et N+1"),
    pytest.param("Quel est le total de l'actif consolidé d'Engie au 31 décembre 2025 ?",
                 {"engie"}, {2025}, id="« total » n'est pas TotalEnergies ; 2026 hors corpus"),
    pytest.param("Entre Engie et LVMH, quel groupe a dégagé le résultat net part du groupe le plus élevé en 2024 ?",
                 {"engie", "lvmh"}, {2024, 2025}, id="deux entreprises"),
    pytest.param("Comment le résultat net part du groupe de TotalEnergies a-t-il évolué entre 2023 et 2024 ?",
                 {"totalenergies"}, {2023, 2024, 2025}, id="plusieurs années -> union"),
    pytest.param("Quels objectifs de certification des matières premières LVMH s'est-il fixés pour 2026 "
                 "dans le cadre de LIFE 360 (DEU 2023) ?",
                 {"lvmh"}, {2023}, id="DEU N prioritaire sur une année cible"),
    pytest.param("Quels sont les secteurs d'activité de TotalEnergies dans son DEU 2024 ?",
                 {"totalenergies"}, {2024}, id="DEU N seul -> N seulement"),
    pytest.param("Quel est le chiffre d'affaires de Shell pour l'exercice 2024 ?",
                 set(), {2024, 2025}, id="entreprise inconnue -> pas de filtre entreprise"),
    pytest.param("Quel est le montant des ventes de LVMH au premier trimestre 2026 ?",
                 {"lvmh"}, set(), id="année hors corpus -> pas de filtre année"),
    pytest.param("Quel est le résultat net de LVMH pour l'exercice 2022 ?",
                 {"lvmh"}, {2023}, id="N hors corpus mais N+1 dedans"),
    pytest.param("Combien d'abonnés Instagram compte la maison Dior ?",
                 set(), set(), id="rien à filtrer"),
    pytest.param("quelle est la dette nette d'ENGIE et de lvmh ?",
                 {"engie", "lvmh"}, set(), id="casse indifférente"),
    pytest.param("Quel est l'objectif de TotalEnergies d'ici 2030 ?",
                 {"totalenergies"}, set(), id="année cible seule -> pas de filtre année"),
]


@pytest.mark.parametrize("question, entreprises, annees", CAS)
def test_extraire_filtres(question, entreprises, annees):
    assert extraire_filtres(question) == {"entreprises": entreprises, "annees_rapport": annees}
