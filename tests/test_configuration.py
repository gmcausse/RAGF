import pytest

from ragf.configuration import ConfigRecherche, charger_configuration


def ecrire_toml(tmp_path, contenu):
    chemin = tmp_path / "configurations.toml"
    chemin.write_text(contenu, encoding="utf-8")
    return chemin


BASE = 'collection = "c"\nmodele_embedding = "m"\nk = 5\n'


def test_charger_lit_la_section_et_garde_les_options_desactivees_par_defaut(tmp_path):
    chemin = ecrire_toml(tmp_path, "[baseline]\n" + BASE + "\n[hyb]\n" + BASE + "hybride = true\n")

    base = charger_configuration("baseline", chemin)
    hyb = charger_configuration("hyb", chemin)

    assert base == ConfigRecherche(nom="baseline", collection="c", modele_embedding="m", k=5)
    assert (base.filtres_metadonnees, base.hybride, base.reranker) == (False, False, None)
    assert hyb.hybride and hyb.nom == "hyb"


def test_un_reglage_mal_orthographie_est_refuse(tmp_path):
    chemin = ecrire_toml(tmp_path, "[hyb]\n" + BASE + "hybirde = true\n")
    with pytest.raises(ValueError, match="hybirde"):
        charger_configuration("hyb", chemin)


def test_un_reglage_obligatoire_manquant_est_refuse(tmp_path):
    chemin = ecrire_toml(tmp_path, '[x]\ncollection = "c"\nk = 5\n')
    with pytest.raises(ValueError, match="modele_embedding"):
        charger_configuration("x", chemin)


def test_une_configuration_absente_est_refusee_avec_la_liste_des_disponibles(tmp_path):
    chemin = ecrire_toml(tmp_path, "[baseline]\n" + BASE)
    with pytest.raises(ValueError, match="baseline"):
        charger_configuration("inconnue", chemin)


def test_k_doit_etre_positif():
    with pytest.raises(ValueError):
        ConfigRecherche(nom="x", collection="c", modele_embedding="m", k=0)


def test_description_pour_ablation():
    base = ConfigRecherche(nom="b", collection="c", modele_embedding="m", k=5)
    complete = ConfigRecherche(nom="t", collection="c", modele_embedding="m", k=5,
                               filtres_metadonnees=True, hybride=True, reranker="BAAI/bge-reranker-v2-m3")
    assert base.description() == "vectorielle (Qdrant cosinus)"
    assert complete.description() == ("hybride BM25 + vectorielle (RRF) + filtres entreprise/année"
                                      " + reranker BAAI/bge-reranker-v2-m3 sur 30 candidats")


def test_le_fichier_du_depot_contient_une_baseline_valide():
    # Lancé depuis la racine du dépôt (testpaths = tests, rootdir = racine).
    base = charger_configuration("baseline")
    assert (base.collection, base.modele_embedding, base.k) == ("naif_350_35__bge-m3", "BAAI/bge-m3", 5)


def test_n_candidats_au_moins_k_avec_reranker():
    with pytest.raises(ValueError, match="n_candidats"):
        ConfigRecherche(nom="x", collection="c", modele_embedding="m", k=5, reranker="r", n_candidats=3)
    ConfigRecherche(nom="x", collection="c", modele_embedding="m", k=5, n_candidats=3)  # sans reranker : ignoré
