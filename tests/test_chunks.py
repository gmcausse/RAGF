import pytest

from ragf.chunks import aplatir_mots, construire_chunks, construire_tous_chunks, fenetres
from ragf.jsonl import ecrire_jsonl, lire_jsonl


@pytest.mark.parametrize("n_mots, taille, recouvrement, attendu", [
    (10, 4, 1, [(0, 4), (3, 7), (6, 10)]),            # cas nominal, tombe juste
    (11, 4, 1, [(0, 4), (3, 7), (6, 10), (9, 11)]),   # dernier chunk court, gardé
    (0, 4, 1, []),                                    # texte vide
    (3, 4, 1, [(0, 3)]),                              # texte plus court qu'un chunk
    (4, 4, 1, [(0, 4)]),                              # exactement un chunk
    (8, 4, 0, [(0, 4), (4, 8)]),                      # sans recouvrement
])
def test_fenetres(n_mots, taille, recouvrement, attendu):
    assert fenetres(n_mots, taille, recouvrement) == attendu


@pytest.mark.parametrize("n_mots, taille, recouvrement", [
    (1000, 350, 35),
    (1001, 350, 35),
    (12345, 350, 35),
])
def test_fenetres_proprietes(n_mots, taille, recouvrement):
    """Propriétés vraies quelle que soit l'entrée, sur des tailles réalistes."""
    resultat = fenetres(n_mots, taille, recouvrement)
    assert resultat[0][0] == 0                       # on commence au premier mot
    assert resultat[-1][1] == n_mots                 # on finit au dernier mot
    for debut, fin in resultat:
        assert 0 < fin - debut <= taille             # aucun chunk vide ni trop long
    for (_, fin_prec), (debut, _) in zip(resultat, resultat[1:]):
        assert fin_prec - debut == recouvrement      # recouvrement exact, aucun trou


@pytest.mark.parametrize("taille, recouvrement", [
    (4, 4),    # pas nul : boucle infinie sans la vérification
    (4, 5),    # pas négatif
    (4, -1),   # recouvrement négatif
    (0, 0),    # taille nulle
])
def test_fenetres_parametres_invalides(taille, recouvrement):
    with pytest.raises(ValueError):
        fenetres(10, taille, recouvrement)


def test_aplatir_mots():
    blocs = [
        {"texte": "Chiffre d'affaires"},     # bloc 0
        {"texte": ""},                       # bloc 1 : vide, ne doit laisser aucune trace
        {"texte": "Il atteint\n 73  Md€"},   # bloc 2 : espaces multiples et retour à la ligne
    ]
    mots, origines = aplatir_mots(blocs)
    assert mots == ["Chiffre", "d'affaires", "Il", "atteint", "73", "Md€"]
    assert origines == [0, 0, 2, 2, 2, 2]


def test_aplatir_mots_liste_vide():
    assert aplatir_mots([]) == ([], [])


def test_aplatir_mots_proprietes():
    """Sur plusieurs blocs : listes alignées, origines croissantes, aucun mot perdu."""
    blocs = [{"texte": f"mot {'x ' * i}fin"} for i in range(20)]
    mots, origines = aplatir_mots(blocs)
    assert len(mots) == len(origines)                    # listes parallèles alignées
    assert origines == sorted(origines)                  # l'ordre des blocs est respecté
    assert len(mots) == sum(len(b["texte"].split()) for b in blocs)  # aucun mot perdu
    for mot, i in zip(mots, origines):
        assert mot in blocs[i]["texte"].split()          # chaque mot vient bien de son bloc


def _bloc(n, page, section, texte):
    """Fabrique un bloc minimal au format des fichiers JSONL."""
    return {"entreprise": "engie", "annee_rapport": 2024, "type": "texte",
            "section": section, "page": page, "texte": texte, "id": f"engie_2024_{n:05d}"}


BLOCS_EXEMPLE = [
    _bloc(0, 10, "A", "un deux trois"),
    _bloc(1, 10, "A", "quatre cinq"),
    _bloc(2, 11, "B", ""),                  # bloc vide : absent de tous les chunks
    _bloc(3, 12, "B", "six sept huit neuf dix"),
]


def test_construire_chunks():
    chunks = construire_chunks(BLOCS_EXEMPLE, taille=4, recouvrement=1)
    # 10 mots, taille 4, recouvrement 1 -> fenêtres (0, 4), (3, 7), (6, 10)
    assert [c["texte"] for c in chunks] == [
        "un deux trois quatre",
        "quatre cinq six sept",
        "sept huit neuf dix",
    ]
    premier, milieu, dernier = chunks
    assert premier["id"] == "engie_2024_c00000"
    assert premier["ids_blocs"] == ["engie_2024_00000", "engie_2024_00001"]
    assert premier["sections"] == ["A"]                          # dédoublonné
    assert (premier["page_debut"], premier["page_fin"]) == (10, 10)
    assert milieu["sections"] == ["A", "B"]                      # chevauche deux sections
    assert milieu["ids_blocs"] == ["engie_2024_00001", "engie_2024_00003"]  # pas le bloc vide
    assert (milieu["page_debut"], milieu["page_fin"]) == (10, 12)
    assert dernier["id"] == "engie_2024_c00002"
    assert all(c["entreprise"] == "engie" and c["annee_rapport"] == 2024 for c in chunks)


def test_construire_chunks_liste_vide():
    assert construire_chunks([], taille=4, recouvrement=1) == []


def test_construire_chunks_aucun_mot_perdu():
    """En retirant le recouvrement, on retrouve exactement le texte d'origine."""
    chunks = construire_chunks(BLOCS_EXEMPLE, taille=4, recouvrement=1)
    mots = chunks[0]["texte"].split()
    for c in chunks[1:]:
        mots += c["texte"].split()[1:]                           # on saute le mot répété
    attendu = " ".join(b["texte"] for b in BLOCS_EXEMPLE).split()
    assert mots == attendu


def test_construire_tous_chunks(tmp_path):
    dossier_blocs = tmp_path / "blocs"
    dossier_chunks = tmp_path / "chunks" / "naif_4_1"
    ecrire_jsonl(BLOCS_EXEMPLE, dossier_blocs / "engie_2024.jsonl")
    ecrire_jsonl(BLOCS_EXEMPLE[:1], dossier_blocs / "engie_2023.jsonl")

    resultats = construire_tous_chunks(dossier_blocs, dossier_chunks, taille=4, recouvrement=1)

    assert list(resultats) == ["engie_2023", "engie_2024"]       # un résultat par DEU, triés
    assert len(resultats["engie_2024"]) == 3
    assert sorted(p.name for p in dossier_chunks.iterdir()) == ["engie_2023.jsonl", "engie_2024.jsonl"]
    assert lire_jsonl(dossier_chunks / "engie_2024.jsonl") == resultats["engie_2024"]  # fichier = retour

