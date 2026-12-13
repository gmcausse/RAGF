from ragf.evaluation import chunk_couvre_preuve, recall, rang_reciproque, moyenne, est_abstention, classer_reponse, extraire_nombres, valeur_retrouvee, exactitude, precision_citations

# Une preuve avec une seule source : Engie, DEU 2025, page 357 (position dans le PDF).
PREUVE = {"element": "total actif au 31/12/2025",
          "sources": [{"entreprise": "engie", "annee_rapport": 2025, "pages": [357]}]}

PREUVE_LVMH = {"element": "capitaux propres part du groupe au 31/12/2025",
               "sources": [{"entreprise": "lvmh", "annee_rapport": 2025, "pages": [340]}]}


def chunk(entreprise, annee, debut, fin):
    """Fabrique un chunk minimal (seuls les champs utilisés par la métrique)."""
    return {"entreprise": entreprise, "annee_rapport": annee, "page_debut": debut, "page_fin": fin}

BON_ENGIE = chunk("engie", 2025, 356, 358)   # couvre PREUVE
BON_LVMH = chunk("lvmh", 2025, 340, 340)     # couvre PREUVE_LVMH
LEURRE = chunk("engie", 2024, 356, 358)      # mauvaise année : ne couvre rien

def test_page_au_milieu_du_chunk():
    assert chunk_couvre_preuve(chunk("engie", 2025, 356, 358), PREUVE)

def test_une_page_chunk():
    assert chunk_couvre_preuve(chunk("engie", 2025, 357, 357), PREUVE)

def test_wrong_entreprise():
    assert not chunk_couvre_preuve(chunk("lvmh", 2025, 356, 358), PREUVE)

def test_wrong_year():
    assert not chunk_couvre_preuve(chunk("engie", 2024, 356, 358), PREUVE)

def test_wrong_page():
    assert not chunk_couvre_preuve(chunk("engie", 2025, 353, 356), PREUVE)


def test_recall_question_piege():
    assert recall([BON_ENGIE, LEURRE], [], 5) is None

def test_recall_preuve_couverte_deux_fois():
    assert recall([BON_LVMH, BON_LVMH], [PREUVE_LVMH], 5) == 1.0

def test_recall_ne_regarde_que_les_k_premiers():
    assert recall([BON_ENGIE, LEURRE, BON_LVMH], [PREUVE_LVMH], 3) == 1.0
    assert recall([BON_ENGIE, LEURRE, BON_LVMH], [PREUVE_LVMH], 2) == 0.0

def test_recall_toutes_preuves_trouvees():
    assert recall([BON_LVMH, BON_ENGIE], [PREUVE_LVMH, PREUVE], 2) == 1.0


def test_rang_question_piege():
    assert rang_reciproque([BON_ENGIE], [], 1) is None

def test_rang_bon_chunk_first():
    assert rang_reciproque([BON_LVMH, BON_ENGIE], [PREUVE_LVMH], 2) == 1

def test_rang_bon_chunk_second():
    assert rang_reciproque([BON_ENGIE, BON_LVMH], [PREUVE_LVMH], 2) == 0.5

def test_rang_bon_chunk_afterk():
    assert rang_reciproque([BON_ENGIE, BON_ENGIE, BON_LVMH], [PREUVE_LVMH], 2) == 0.0

def test_rang_deux_preuves():
    assert rang_reciproque([LEURRE, BON_LVMH, LEURRE, BON_ENGIE], [PREUVE, PREUVE_LVMH], 4) == 0.5


def test_moyenne_ignore_les_none():
    assert moyenne([1.0, None, 0.5]) == 0.75


def test_moyenne_que_des_none():
    assert moyenne([None, None]) is None


def test_moyenne_de_zeros_vaut_zero():
    # une somme nulle n'est pas une absence de valeurs : un échec complet doit apparaître comme 0
    assert moyenne([0.0, 0.0]) == 0.0


MESSAGE = "Je ne trouve pas cette information dans les documents fournis."


def test_abstention_message_exact():
    assert est_abstention(MESSAGE, MESSAGE)


def test_abstention_mise_en_forme_ignoree():
    # guillemets, gras, retour à la ligne, point final oublié : toujours une abstention
    assert est_abstention(f"« {MESSAGE} »", MESSAGE)
    assert est_abstention(f'"{MESSAGE}"', MESSAGE)
    assert est_abstention(f"**{MESSAGE}**\n", MESSAGE)
    assert est_abstention(MESSAGE.rstrip("."), MESSAGE)


def test_abstention_vraie_reponse():
    assert not est_abstention("Le chiffre d'affaires s'élève à 73 812 millions d'euros [1].", MESSAGE)


def test_abstention_puis_reponse_quand_meme():
    # commence par le message mais répond ensuite : ce n'est pas une abstention
    assert not est_abstention(f"{MESSAGE} Toutefois, le passage [2] indique 4 106 M€.", MESSAGE)


QUESTION_PIEGE = {"type": "piege", "preuves": []}
QUESTION_SIMPLE = {"type": "chiffre", "preuves": [PREUVE]}
QUESTION_COMPARAISON = {"type": "comparaison", "preuves": [PREUVE, PREUVE_LVMH]}
REPONSE = "Le total de l'actif s'élève à 169 249 millions d'euros [1]."


def test_classer_piege():
    assert classer_reponse(QUESTION_PIEGE, [LEURRE], MESSAGE, MESSAGE) == "piege_abstention"
    assert classer_reponse(QUESTION_PIEGE, [LEURRE], REPONSE, MESSAGE) == "piege_reponse"


def test_classer_preuves_dans_les_passages():
    assert classer_reponse(QUESTION_SIMPLE, [LEURRE, BON_ENGIE], REPONSE, MESSAGE) == "reponse_avec_preuves"
    assert classer_reponse(QUESTION_SIMPLE, [LEURRE, BON_ENGIE], MESSAGE, MESSAGE) == "faux_refus"


def test_classer_preuves_absentes():
    assert classer_reponse(QUESTION_SIMPLE, [LEURRE], MESSAGE, MESSAGE) == "abstention_justifiee"
    assert classer_reponse(QUESTION_SIMPLE, [LEURRE], REPONSE, MESSAGE) == "reponse_sans_preuves"


def test_classer_comparaison_une_seule_preuve():
    # une preuve sur deux : la réponse n'était pas complètement disponible, s'abstenir est justifié
    assert classer_reponse(QUESTION_COMPARAISON, [BON_ENGIE], MESSAGE, MESSAGE) == "abstention_justifiee"


def test_extraire_milliers_et_decimales():
    # espace fine insécable ( ) entre les milliers, virgule décimale
    assert extraire_nombres("27 263 et 57,2") == [(27263.0, None, None), (57.2, None, None)]


def test_extraire_echelle_et_gras():
    assert extraire_nombres("**4,4 milliards d’euros** en 2024 [1]") == [(4.4, "milliards", "EUR"), (2024.0, None, None), (1.0, None, None)]


def test_extraire_unite_n_est_pas_une_echelle():
    # « G$ » = milliards de dollars ; « GW » = gigawatts, une unité : pas d'échelle
    assert extraire_nombres("15,8 G$") == [(15.8, "G", "USD")]
    assert extraire_nombres("57,2 GW") == [(57.2, None, None)]


def test_extraire_virgule_suivie_d_une_espace():
    # « scopes 1, 2 et 3 » : trois nombres, pas un décimal
    assert extraire_nombres("scopes 1, 2 et 3") == [(1.0, None, None), (2.0, None, None), (3.0, None, None)]


def test_valeur_retrouvee_en_millions():
    nombres = extraire_nombres("Les produits des ventes s'élèvent à **195 610 millions de dollars** en 2024 [1].")
    assert valeur_retrouvee(nombres, 195610, "MUSD", 0.005)


def test_valeur_retrouvee_en_milliards_arrondis():
    # « 195,6 milliards » = 195 600 millions : écart de 0,005 %, dans la tolérance de 0,5 %
    assert valeur_retrouvee(extraire_nombres("195,6 milliards de dollars"), 195610, "MUSD", 0.005)


def test_valeur_d_une_autre_annee_refusee():
    # 218 945 = produits des ventes 2023 : 12 % d'écart, refusé
    assert not valeur_retrouvee(extraire_nombres("218 945 millions de dollars"), 195610, "MUSD", 0.005)


def test_valeur_grandeur_voisine_refusee():
    # q028 : 2 300 boutiques (Mode et Maroquinerie) au lieu de 6 283 (groupe)
    assert not valeur_retrouvee(extraire_nombres("Environ 2 300 boutiques au 31 décembre 2025 [1]."), 6283, "boutiques", 0)


def test_valeur_echelle_ignoree_hors_millions():
    # « G » ne multiplie que si la valeur attendue est en millions
    assert valeur_retrouvee(extraire_nombres("3,01 € par action"), 3.01, "EUR", 0.005)


QUESTION_COMPARAISON_CHIFFREE = {"type": "comparaison", "valeurs": [
    {"valeur": 4106, "unite": "MEUR", "tolerance": 0.005, "derivee": False},
    {"valeur": 12550, "unite": "MEUR", "tolerance": 0.005, "derivee": False},
    {"valeur": 8444, "unite": "MEUR", "tolerance": 0.005, "derivee": True}]}


def test_exactitude_toutes_les_valeurs():
    reponse = "LVMH (12 550 M€ [2]) devance Engie (4 106 M€ [1])."
    assert exactitude(QUESTION_COMPARAISON_CHIFFREE, reponse) == 1.0   # l'écart (dérivé) n'est pas exigé


def test_exactitude_une_valeur_sur_deux():
    assert exactitude(QUESTION_COMPARAISON_CHIFFREE, "Engie : 4 106 M€ [1].") == 0.5


def test_exactitude_abstention_vaut_zero():
    assert exactitude(QUESTION_COMPARAISON_CHIFFREE, MESSAGE) == 0.0


def test_exactitude_sans_valeur_a_verifier():
    assert exactitude({"type": "piege", "valeurs": []}, MESSAGE) is None


def test_precision_sans_objet():
    assert precision_citations(QUESTION_PIEGE, [LEURRE], [1]) is None      # piège : pas de preuve
    assert precision_citations(QUESTION_SIMPLE, [BON_ENGIE], []) is None   # aucune citation


def test_precision_toutes_pertinentes():
    assert precision_citations(QUESTION_SIMPLE, [LEURRE, BON_ENGIE], [2]) == 1.0


def test_precision_une_sur_deux():
    # [1] = LEURRE (non pertinent), [2] = BON_ENGIE (pertinent)
    assert precision_citations(QUESTION_SIMPLE, [LEURRE, BON_ENGIE], [2, 1]) == 0.5


def test_precision_citation_inventee():
    # [7] n'existe pas (2 passages) : compte comme non pertinente, au lieu de disparaître du calcul
    assert precision_citations(QUESTION_SIMPLE, [LEURRE, BON_ENGIE], [2, 7]) == 0.5


def test_valeur_mauvaise_devise_refusee():
    # q011 : TotalEnergies publie en dollars ; « 27 263 millions d'euros » ne doit pas compter
    assert not valeur_retrouvee(extraire_nombres("27 263 millions d’euros"), 27263, "MUSD", 0.005)
    assert valeur_retrouvee(extraire_nombres("27 263 millions de dollars"), 27263, "MUSD", 0.005)
    assert valeur_retrouvee(extraire_nombres("27 263 M$"), 27263, "MUSD", 0.005)


def test_valeur_sans_devise_acceptee():
    # aucune devise écrite : on ne peut pas trancher, le nombre est accepté
    assert valeur_retrouvee(extraire_nombres("La trésorerie s'élève à 27 263 millions."), 27263, "MUSD", 0.005)
