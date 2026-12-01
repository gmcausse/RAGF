from ragf.evaluation import chunk_couvre_preuve, recall, rang_reciproque, moyenne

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
