from ragf.generer_reponses import ids_deja_faits


def test_ids_fichier_absent(tmp_path):
    # premier lancement : le fichier de réponses n'existe pas encore
    assert ids_deja_faits(tmp_path / "absent.jsonl") == set()


def test_ids_deux_lignes(tmp_path):
    chemin = tmp_path / "r.jsonl"
    chemin.write_text('{"id": "q001", "reponse": "..."}\n{"id": "q002", "reponse": "..."}\n', encoding="utf-8")
    assert ids_deja_faits(chemin) == {"q001", "q002"}


def test_ids_derniere_ligne_coupee(tmp_path):
    # arrêt pendant l'écriture de q002 : sa ligne est incomplète, la question sera refaite
    chemin = tmp_path / "r.jsonl"
    chemin.write_text('{"id": "q001", "reponse": "..."}\n{"id": "q002", "repo', encoding="utf-8")
    assert ids_deja_faits(chemin) == {"q001"}


def test_ids_lignes_vides_ignorees(tmp_path):
    chemin = tmp_path / "r.jsonl"
    chemin.write_text('\n{"id": "q003"}\n\n', encoding="utf-8")
    assert ids_deja_faits(chemin) == {"q003"}
