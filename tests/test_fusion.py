"""Cahier des charges de fusion_rrf."""
import pytest

from ragf.fusion import fusion_rrf


def test_exemple_a_deux_listes():
    # a : 1/61 + 1/62 ; c : 1/63 + 1/61 ; b : 1/62 ; e : 1/63
    resultat = fusion_rrf([["a", "b", "c"], ["c", "a", "e"]])
    assert [i for i, _ in resultat] == ["a", "c", "b", "e"]
    assert resultat[0][1] == pytest.approx(1 / 61 + 1 / 62)
    assert resultat[-1][1] == pytest.approx(1 / 63)


def test_present_dans_deux_listes_bat_premier_dans_une_seule():
    # x : 1/61 seulement ; y : 1/62 + 1/62 ≈ 0,0323 > 0,0164
    resultat = fusion_rrf([["x", "y"], ["z", "y"]])
    assert resultat[0][0] == "y"


def test_une_seule_liste_garde_son_ordre():
    assert [i for i, _ in fusion_rrf([["c", "a", "b"]])] == ["c", "a", "b"]


def test_ex_aequo_departages_par_identifiant():
    # a et b ont exactement le même score (1/61 + 1/62) : ordre alphabétique, quel que soit l'ordre des listes
    assert [i for i, _ in fusion_rrf([["b", "a"], ["a", "b"]])] == ["a", "b"]
    assert [i for i, _ in fusion_rrf([["a", "b"], ["b", "a"]])] == ["a", "b"]


def test_parametre_k():
    resultat = fusion_rrf([["a", "b"]], k=0)
    assert [s for _, s in resultat] == pytest.approx([1.0, 0.5])


def test_listes_vides():
    assert fusion_rrf([]) == []
    assert fusion_rrf([[], ["a"]]) == [("a", pytest.approx(1 / 61))]
