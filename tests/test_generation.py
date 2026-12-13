import pytest

from ragf.generation import MESSAGE_ABSTENTION, PROMPT_SYSTEME, construire_messages, formater_passages, numeros_cites

PASSAGES = [
    {"entreprise": "engie", "annee_rapport": 2024, "page_debut": 12, "texte": "La dette nette s'établit à 33 Md€."},
    {"entreprise": "lvmh", "annee_rapport": 2023, "page_debut": 7, "texte": "Les ventes progressent de 9 %."},
]


def test_formater_passages():
    assert formater_passages(PASSAGES) == (
        "[1] (engie, DEU 2024, p. 12)\nLa dette nette s'établit à 33 Md€.\n\n"
        "[2] (lvmh, DEU 2023, p. 7)\nLes ventes progressent de 9 %."
    )


def test_formater_passages_liste_vide():
    assert formater_passages([]) == ""


def test_construire_messages():
    messages = construire_messages("Quelle est la dette d'Engie ?", PASSAGES)
    assert [m["role"] for m in messages] == ["system", "user"]
    assert messages[0]["content"] == PROMPT_SYSTEME
    assert MESSAGE_ABSTENTION in PROMPT_SYSTEME
    user = messages[1]["content"]
    assert "[1] (engie, DEU 2024, p. 12)" in user and "[2] (lvmh, DEU 2023, p. 7)" in user
    assert user.rstrip().endswith("Question : Quelle est la dette d'Engie ?")  # la question en dernier


@pytest.mark.parametrize("reponse, attendu", [
    ("La dette baisse [2]. Les ventes montent [1][2].", [2, 1]),   # exemple de la docstring
    ("Aucune citation ici.", []),                                  # rien à trouver
    (MESSAGE_ABSTENTION, []),                                      # abstention
    ("Voir [10] et [3].", [10, 3]),                                # nombres à plusieurs chiffres
    ("Format non reconnu [1, 2] ni [a].", []),                     # seul [n] compte
    ("Répété [3] [3] [3].", [3]),                                  # doublons supprimés
    ("Ventes **37 770 M€**【3】.", [3]),                            # crochets pleine largeur (q003)
    ("Politique de dividende【2†L1-L5】【5】.", [2, 5]),              # format « †Lx-Ly » (q008)
    ("Mélange [1] et 【4】 puis [1].", [1, 4]),                     # les deux formats dans une réponse
])
def test_numeros_cites(reponse, attendu):
    assert numeros_cites(reponse) == attendu


def test_numeros_cites_renvoie_des_entiers():
    assert all(isinstance(n, int) for n in numeros_cites("Voir [1] et [2]."))
