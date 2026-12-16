import pytest

from ragf.blocs import (SEUIL_REPETITION, FilDesSections, contextes_par_page, filtrer_parasites, nettoyer,
                        numero_titre, reparer_glyphes, retirer_controles)


@pytest.mark.parametrize("titre, attendu", [
    ("14.3.1 Détail", ("num", (14, 3, 1))),
    ("2.1. Indépendance", ("num", (2, 1))),
    ("14.1.1.3Prêts", ("num", (14, 1, 1, 3))),
    ("1. VINS ", ("num", (1,))),
    ("NOTE 14 ENDETTEMENT", ("note", (14,))),
    ("Note 1 Principes", ("note", (1,))),
    ("48 Mt CO2", None),
    ("DESCRIPTION", None),
    ("3Prêts", None),
    ("  14.3 Titre avec espaces  ", ("num", (14, 3))),
])
def test_numero_titre(titre, attendu):
    assert numero_titre(titre) == attendu


def suivre(titres):
    fil = FilDesSections()
    for titre in titres:
        fil.titre(titre)
    return fil.chemin


def test_fil_un_titre_n_est_rattache_qu_a_ses_prefixes():
    # « 4. Fournisseurs transactionnels » (élément de liste pris pour un titre) ne coiffe pas la suite
    assert suivre(["3.2 PLAN DE VIGILANCE", "4. Fournisseurs transactionnels", "4.1 GOUVERNANCE"]) == \
        "4. Fournisseurs transactionnels > 4.1 GOUVERNANCE"
    assert suivre(["4. Fournisseurs transactionnels", "3.2.5 Table de concordance"]) == "3.2.5 Table de concordance"
    assert suivre(["6.1 EXAMEN", "6.1.1 Rapport", "6.2 COMPTES CONSOLIDÉS", "6.2.2 Notes"]) == \
        "6.2 COMPTES CONSOLIDÉS > 6.2.2 Notes"


def test_fil_une_note_est_l_enfant_de_la_section_en_cours():
    titres = ["6.2 COMPTES CONSOLIDÉS", "6.2.2 Notes", "NOTE 14 INSTRUMENTS FINANCIERS", "14.3 Dettes", "14.3.1 Détail"]
    assert suivre(titres) == "6.2 COMPTES CONSOLIDÉS > 6.2.2 Notes > NOTE 14 INSTRUMENTS FINANCIERS > 14.3 Dettes > 14.3.1 Détail"
    # nouvelle note : les sous-parties de l'ancienne disparaissent, la section reste
    assert suivre(titres + ["NOTE 15 RISQUES"]) == "6.2 COMPTES CONSOLIDÉS > 6.2.2 Notes > NOTE 15 RISQUES"


def test_fil_un_titre_qui_ne_suit_pas_la_note_la_ferme():
    titres = ["6.2 COMPTES CONSOLIDÉS", "NOTE 27 Évènements postérieurs", "6.4 COMPTES SOCIAUX", "NOTE 9 CAPITAUX PROPRES",
              "9.2 Évolution"]
    assert suivre(titres) == "6.4 COMPTES SOCIAUX > NOTE 9 CAPITAUX PROPRES > 9.2 Évolution"


def test_fil_titre_non_numerote():
    fil = FilDesSections()
    assert fil.titre("DESCRIPTION") is False and fil.chemin == ""
    assert fil.titre("1.6 PRÉSENTATION") is True and fil.chemin == "1.6 PRÉSENTATION"


def test_contextes_par_page():
    entetes = {1: ["6 Informations financières Examen de la situation financière"],
               2: ["Informations financières", "Comptes sociaux au 31 décembre 2024"],
               4: ["342"], 5: ["8"], 7: ["8"]}
    pieds = {1: ["ENGIE - DEU 2024 341"], 6: ["Chapitre 8 / États financiers"]}
    contextes = contextes_par_page(entetes, pieds, range(1, 8))
    assert contextes[1] == ("Informations financières Examen de la situation financière", 6)  # numéro retiré
    assert contextes[2] == ("Informations financières › Comptes sociaux au 31 décembre 2024", 6)
    assert contextes[3] == contextes[2]                                  # page sans bandeau : hérite
    assert contextes[4] == contextes[2]                                  # 342 : numéro de page, pas de chapitre
    assert contextes[5] == ("Chapitre 8", 8)                             # nouveau chapitre sans titre
    assert contextes[6] == ("Chapitre 8 / États financiers", 8)
    assert contextes[7] == ("Chapitre 8 / États financiers", 8)          # même chapitre : hérite


def test_contextes_sans_numeros_de_chapitre():
    # LVMH : aucun numéro dans les bandeaux, le chapitre est la première partie du contexte
    entetes = {1: ["Rapport de gestion"], 2: ["États financiers", "Bilan consolidé"],
               3: ["États financiers", "Annexe aux comptes consolidés"]}
    entetes |= {4: ["États financiers Annexe aux comptes consolidés"],        # bandeau en un seul morceau
                5: ["États financiers"], 6: ["Autres informations"]}
    contextes = contextes_par_page(entetes, {}, range(1, 7))
    chapitres = [contextes[p][1] for p in range(1, 7)]
    assert chapitres[1] == chapitres[2] == chapitres[3] == chapitres[4]      # même chapitre
    assert len({chapitres[0], chapitres[1], chapitres[5]}) == 3                # trois chapitres distincts


def test_reparer_glyphes():
    assert reparer_glyphes("relever les dé˱s, ses ˶liales, la ˳exibilité, l'In˸ation") == \
        "relever les défis, ses filiales, la flexibilité, l'Inflation"
    # la césure avale l'espace, pas le retour à la ligne (lignes d'un tableau)
    assert reparer_glyphes("ralentis\u00ad sement") == "ralentissement"
    assert reparer_glyphes("| a\u00ad |\n| b |") == "| a|\n| b |"


def test_nettoyer():
    # caractère de contrôle (LVMH), espaces doubles, retour à la ligne, espace final
    assert nettoyer("2.1.1 \x07Évolution  du\nportefeuille ") == "2.1.1 Évolution du portefeuille"
    assert nettoyer("dévelop\u00ad\npement des ˶liales") == "développement des filiales"  # césure en fin de ligne


def test_retirer_controles_garde_les_lignes_d_un_tableau():
    tableau = "| A | B |\n|---|---|\n| 1 \x07| 2 |"
    assert retirer_controles(tableau) == "| A | B |\n|---|---|\n| 1 | 2 |"


def test_filtrer_parasites():
    def bloc(texte, type_bloc="texte"):
        return {"type": type_bloc, "texte": texte}

    blocs = (
        [bloc("Un vrai paragraphe."), bloc("-"), bloc("|---|", "tableau")]
        + [bloc("CH1")] * (SEUIL_REPETITION + 1)        # artefact répété
        + [bloc("PRINCIPES COMPTABLES")] * 27             # intertitre légitime répété
    )
    textes = [b["texte"] for b in filtrer_parasites(blocs)]
    assert "Un vrai paragraphe." in textes
    assert "|---|" in textes                              # un tableau n'est jamais retiré
    assert textes.count("PRINCIPES COMPTABLES") == 27
    assert "-" not in textes and "CH1" not in textes
