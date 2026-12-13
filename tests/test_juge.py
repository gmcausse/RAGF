from ragf.generation import MESSAGE_ABSTENTION
from ragf.juge import a_juger, construire_messages_juge, lire_verdict

PASSAGES = [
    {"entreprise": "lvmh", "annee_rapport": 2025, "page_debut": 16, "texte": "Mode et Maroquinerie : ventes 37 770."},
    {"entreprise": "lvmh", "annee_rapport": 2025, "page_debut": 320, "texte": "Total des ventes : 80 807."},
]


def test_lire_verdict_formes_tolerees():
    assert lire_verdict("...\nVERDICT: FIDELE") == "fidele"
    assert lire_verdict("**VERDICT : Infidèle**") == "infidele"
    assert lire_verdict("verdict: partiel") == "partiel"
    assert lire_verdict("**Verdict** : INFIDELE") == "infidele"   # astérisques AVANT les deux-points (vu sur q003)
    assert lire_verdict("VERDICT : **partiel**") == "partiel"


def test_lire_verdict_prend_le_dernier():
    # le juge peut citer les formes possibles en réfléchissant : seul le verdict final compte
    assert lire_verdict("Hésitation entre VERDICT: FIDELE et autre chose.\nVERDICT: PARTIEL") == "partiel"


def test_lire_verdict_introuvable():
    assert lire_verdict("Je pense que la réponse est correcte.") is None


def test_messages_juge_seulement_les_passages_cites():
    messages = construire_messages_juge("Ventes de LVMH en 2025 ?", "37 770 M€ [1].", PASSAGES, [1])
    contenu = messages[1]["content"]
    assert "[1] (lvmh, DEU 2025, p. 16)" in contenu
    assert "80 807" not in contenu                      # le passage [2], non cité, n'est pas montré


def test_messages_juge_citation_invalide_signalee():
    contenu = construire_messages_juge("Q ?", "R [7].", PASSAGES, [7])[1]["content"]
    assert "[7] (passage inexistant" in contenu


def test_a_juger():
    avec_preuves = {"preuves": [{"element": "x", "sources": []}]}
    assert a_juger(avec_preuves, "Les ventes s'élèvent à 80 807 M€ [2].")
    assert not a_juger(avec_preuves, MESSAGE_ABSTENTION)          # abstention : rien à juger
    assert not a_juger({"preuves": []}, "Réponse à une question piège.")
