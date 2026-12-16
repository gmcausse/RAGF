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



# ---------------------------------------------------------------------------------------------------
# Découpage par structure
# ---------------------------------------------------------------------------------------------------
from ragf.chunks import construire_chunks_structures, couper_tableau, entete_chunk, nb_mots  # noqa: E402


def bloc_s(n, page, section, texte, type_bloc="texte", contexte="Informations financières"):
    return {"id": f"engie_2024_{n:05d}", "entreprise": "engie", "annee_rapport": 2024, "type": type_bloc,
            "section": section, "contexte": contexte, "page": page, "texte": texte}


def test_entete_chunk_garde_les_trois_derniers_titres():
    bloc = bloc_s(0, 1, "6.4 COMPTES SOCIAUX > 6.4.2 Notes > NOTE 9 CAPITAUX PROPRES > 9.2 Évolution", "x")
    assert entete_chunk(bloc) == ("[Engie — DEU 2024 — Informations financières — "
                                  "6.4.2 Notes > NOTE 9 CAPITAUX PROPRES > 9.2 Évolution]")
    assert entete_chunk(bloc_s(0, 1, "", "x", contexte=None)) == "[Engie — DEU 2024]"


TABLEAU = "\n".join(["| Poste | 2024 |", "|---|---|"] + [f"| ligne{i} un deux | {i} |" for i in range(10)])


def test_couper_tableau_repete_l_en_tete_et_respecte_la_taille():
    morceaux = couper_tableau(TABLEAU, taille=20)
    assert len(morceaux) > 1
    assert all(m.startswith("| Poste | 2024 |\n|---|---|\n") for m in morceaux)    # en-tête répété
    assert all(nb_mots(m) <= 20 for m in morceaux)
    lignes = [l for m in morceaux for l in m.split("\n")[2:]]
    assert lignes == TABLEAU.split("\n")[2:]                                        # aucune ligne perdue, dans l'ordre


def test_couper_tableau_ligne_trop_longue_coupee_en_mots():
    morceaux = couper_tableau("| a |\n|---|\n| " + "mot " * 30 + "|", taille=10)
    assert all(nb_mots(m) <= 10 for m in morceaux)


BLOCS_S = [
    bloc_s(0, 10, "6.2 COMPTES", "un deux trois"),
    bloc_s(1, 10, "6.2 COMPTES", "quatre cinq"),
    bloc_s(2, 11, "6.2 COMPTES", "six sept huit neuf"),        # dépasse 6 mots avec les précédents
    bloc_s(3, 11, "6.3 AUTRE", "dix"),                         # nouvelle section : nouveau chunk
    bloc_s(4, 12, "6.3 AUTRE", "  "),                          # bloc vide : ignoré
]


def test_construire_chunks_structures_par_section_sans_couper_les_blocs():
    chunks = construire_chunks_structures(BLOCS_S, taille=6, recouvrement=1, avec_entete=False)
    assert [c["texte"] for c in chunks] == ["un deux trois\nquatre cinq", "six sept huit neuf", "dix"]
    assert [c["sections"] for c in chunks] == [["6.2 COMPTES"], ["6.2 COMPTES"], ["6.3 AUTRE"]]
    assert [c["id"] for c in chunks] == ["engie_2024_s00000", "engie_2024_s00001", "engie_2024_s00002"]
    assert chunks[0]["ids_blocs"] == ["engie_2024_00000", "engie_2024_00001"]
    assert (chunks[1]["page_debut"], chunks[1]["page_fin"]) == (11, 11)
    assert chunks[2]["ids_blocs"] == ["engie_2024_00003"]       # pas le bloc vide


def test_construire_chunks_structures_avec_entete():
    sans = construire_chunks_structures(BLOCS_S, taille=6, recouvrement=1, avec_entete=False)
    avec = construire_chunks_structures(BLOCS_S, taille=6, recouvrement=1, avec_entete=True)
    assert [c["entete"] for c in sans] == [c["entete"] for c in avec]          # champ toujours présent
    assert avec[0]["texte"] == avec[0]["entete"] + "\n" + sans[0]["texte"]     # même découpage, titre en tête
    assert avec[0]["entete"] == "[Engie — DEU 2024 — Informations financières — 6.2 COMPTES]"


def test_construire_chunks_structures_bloc_trop_long():
    blocs = [bloc_s(0, 1, "A", " ".join(f"m{i}" for i in range(10))),
             bloc_s(1, 2, "A", TABLEAU, type_bloc="tableau")]
    chunks = construire_chunks_structures(blocs, taille=20, recouvrement=2, avec_entete=False)
    assert all(nb_mots(c["texte"]) <= 20 for c in chunks)
    assert chunks[0]["texte"].startswith("m0 m1")
    assert sum(c["texte"].count("| Poste | 2024 |") for c in chunks) > 1      # tableau coupé, en-tête répété
