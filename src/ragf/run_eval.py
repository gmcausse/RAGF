"""Évaluation de la recherche sur le jeu de questions : Recall@5, Recall@20 et MRR (top 20).

Usage, depuis la racine du dépôt (venv activé) :
    python -m ragf.run_eval                              (lot dev, configuration « baseline »)
    python -m ragf.run_eval --configuration filtres      (réglages lus dans configurations.toml)

N'appelle pas le LLM : aucun quota Groq consommé.
Sorties :
    eval/resultats/recherche_<configuration>.jsonl   un résultat par question (pour l'analyse des échecs)
    eval/ablation.csv                                 ligne de la configuration (créée ou mise à jour)
Le lot test ne s'utilise qu'une fois, à la fin (voir eval/README.md).
Un seul programme à la fois peut ouvrir le dossier Qdrant : fermer le client d'un notebook avant.
"""
import argparse
import csv
import time
from datetime import date
from pathlib import Path

from ragf.configuration import charger_configuration
from ragf.evaluation import moyenne, rang_reciproque, recall
from ragf.jsonl import ecrire_jsonl, lire_jsonl
from ragf.recherche import preparer_index_bm25, preparer_reranker, rechercher

K_MAX = 20  # on cherche 20 chunks une seule fois ; les 5 premiers sont ceux que verrait le LLM


def evaluer_question(question, modele, client, config, index_bm25=None, reranker=None):
    """Métriques de recherche pour une question du jeu d'évaluation.

    question : une ligne de questions.jsonl (dict avec "id", "type", "question", "preuves", ...).
    config   : la ConfigRecherche évaluée ; index_bm25, reranker : voir preparer_index_bm25 et
               preparer_reranker (None si l'option n'est pas activée).
    Renvoie un dict :
        {"id": ..., "type": ...,
         "recall_5": ..., "recall_20": ..., "rr": ...,       (None pour une question piège)
         "top": [identifiants des K_MAX chunks trouvés, dans l'ordre]}
    """
    # Une seule recherche à K_MAX : les chunks sont triés, donc les 5 premiers sont exactement
    # ceux qu'aurait renvoyés une recherche à k = 5.
    chunks = rechercher(question["question"], modele, client, config, limite=K_MAX,
                        index_bm25=index_bm25, reranker=reranker)
    preuves = question["preuves"]
    return {
        "id": question["id"],
        "type": question["type"],
        "recall_5": recall(chunks, preuves, 5),
        "recall_20": recall(chunks, preuves, K_MAX),
        "rr": rang_reciproque(chunks, preuves, K_MAX),
        "top": [chunk["id"] for chunk in chunks],
    }


def resumer(resultats):
    """Moyennes par groupe : « tous » puis chaque type de question (les pièges n'ont pas de score)."""
    groupes = {"tous": resultats}
    for r in resultats:
        groupes.setdefault(r["type"], []).append(r)
    resume = {}
    for nom, liste in groupes.items():
        resume[nom] = {
            "n": sum(1 for r in liste if r["recall_5"] is not None),
            "recall_5": moyenne([r["recall_5"] for r in liste]),
            "recall_20": moyenne([r["recall_20"] for r in liste]),
            "mrr": moyenne([r["rr"] for r in liste]),
        }
    return resume


def afficher(resume):
    print(f"\n{'groupe':<13}{'n':>4}{'R@5':>8}{'R@20':>8}{'MRR':>8}")
    for nom, m in resume.items():
        if m["n"] == 0:
            continue  # pièges : pas de métrique de recherche
        print(f"{nom:<13}{m['n']:>4}{m['recall_5']:>8.3f}{m['recall_20']:>8.3f}{m['mrr']:>8.3f}")


def maj_ablation(chemin, configuration, valeurs):
    """Écrit les scores dans la ligne `configuration` d'ablation.csv (ajoutée si absente).

    Ajoute aussi les colonnes manquantes (ex. recall_at_20) sans toucher aux autres valeurs.
    """
    with open(chemin, newline="", encoding="utf-8") as f:
        lecteur = csv.DictReader(f)
        colonnes, lignes = list(lecteur.fieldnames), list(lecteur)
    for col in valeurs:
        if col not in colonnes:
            colonnes.insert(colonnes.index("mrr") if col == "recall_at_20" else len(colonnes), col)
    ligne = next((l for l in lignes if l["configuration"] == configuration), None)
    if ligne is None:
        ligne = {"configuration": configuration}
        lignes.append(ligne)
    ligne.update({k: str(v) for k, v in valeurs.items()})
    ligne["date"] = date.today().isoformat()
    with open(chemin, "w", newline="", encoding="utf-8") as f:
        ecrivain = csv.DictWriter(f, fieldnames=colonnes, restval="")
        ecrivain.writeheader()
        ecrivain.writerows(lignes)


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--configuration", default="baseline",
                        help="section de configurations.toml ; aussi le nom de la ligne dans ablation.csv")
    parser.add_argument("--lot", choices=["dev", "test"], default="dev")
    parser.add_argument("--questions", type=Path, default=Path("eval/questions.jsonl"))
    parser.add_argument("--qdrant", type=Path, default=Path("data/processed/qdrant"))
    parser.add_argument("--device", default="mps", help="mps (GPU du Mac) ou cpu")
    args = parser.parse_args()

    config = charger_configuration(args.configuration)  # avant tout chargement lourd : échouer vite

    questions = [q for q in lire_jsonl(args.questions) if q["lot"] == args.lot]
    if any(q["a_verifier"] for q in questions):
        raise SystemExit("Des questions sont encore marquées a_verifier : les relire avant d'évaluer.")
    if args.lot == "test":
        print("⚠️ Lot test : à n'utiliser qu'une fois, pour la mesure finale.")

    from qdrant_client import QdrantClient
    from sentence_transformers import SentenceTransformer

    print(f"{len(questions)} questions (lot {args.lot}), configuration « {config.nom} » : "
          f"{config.description()}, collection {config.collection}")
    print("Chargement du modèle d'embedding et de l'index…")
    modele = SentenceTransformer(config.modele_embedding, device=args.device)
    reranker = preparer_reranker(config, args.device)
    client = QdrantClient(path=str(args.qdrant))
    try:
        t0 = time.time()
        index_bm25 = preparer_index_bm25(client, config)
        if index_bm25 is not None:
            print(f"Index BM25 : {len(index_bm25.chunks)} chunks, {time.time() - t0:.1f} s")
        t0 = time.time()
        resultats = [evaluer_question(q, modele, client, config, index_bm25, reranker) for q in questions]
    finally:
        client.close()
    duree = time.time() - t0
    print(f"Recherche : {duree:.1f} s, soit {duree / len(questions):.2f} s par question")

    resume = resumer(resultats)
    afficher(resume)

    sortie = Path("eval/resultats") / f"recherche_{args.configuration}_{args.lot}.jsonl"
    ecrire_jsonl(resultats, sortie)
    print(f"\nRésultats par question : {sortie}")
    if args.lot == "dev":
        tous = resume["tous"]
        maj_ablation(Path("eval/ablation.csv"), args.configuration,
                     {"recherche": config.description(), "k": config.k,
                      "recall_at_5": round(tous["recall_5"], 3),
                      "recall_at_20": round(tous["recall_20"], 3),
                      "mrr": round(tous["mrr"], 3)})
        print(f"eval/ablation.csv : ligne « {args.configuration} » mise à jour")


if __name__ == "__main__":
    main()
