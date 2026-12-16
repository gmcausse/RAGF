"""Génère et enregistre les réponses du LLM pour le jeu d'évaluation (consomme le quota Groq).

Usage, depuis la racine du dépôt (venv activé) :
    python -m ragf.generer_reponses --limite 2      (essai sur 2 questions)
    python -m ragf.generer_reponses                 (lot dev ; relancer le lendemain si le quota est atteint)

Reprenable : le fichier de sortie sert de mémoire. Au démarrage, les questions déjà présentes
sont sautées ; chaque réponse est ajoutée dès qu'elle est reçue. Un arrêt (quota, Ctrl+C, coupure)
ne fait perdre que la question en cours.

Sortie : eval/reponses/<configuration>_<lot>.jsonl, une ligne par question :
    id, question, reponse, passages (ceux envoyés au LLM, avec leur texte), modele, k, latence_s, date.
Les métriques de génération se calculent ensuite à partir de ce fichier, sans nouvel appel.
"""
import argparse
import json
import time
from datetime import datetime
from pathlib import Path

from ragf.configuration import charger_configuration
from ragf.generation import MODELE_PAR_DEFAUT, creer_client, generer
from ragf.jsonl import lire_jsonl
from ragf.recherche import preparer_index_bm25, preparer_reranker, rechercher

CHAMPS_PASSAGE = ["id", "entreprise", "annee_rapport", "page_debut", "page_fin", "score", "texte"]


def ids_deja_faits(chemin):
    """Identifiants des questions déjà présentes dans le fichier de réponses.

    chemin : chemin du fichier JSONL de sortie (il peut ne pas exister encore).
    Renvoie un ensemble (set) d'identifiants, par exemple {"q001", "q002"}.
    Une ligne illisible (arrêt pendant son écriture) est ignorée : la question sera refaite.
    """

    if not Path(chemin).exists():
        return set()
    ids = set()
    with open(chemin, encoding="utf-8") as f:
        for ligne in f:
            try:
                objet = json.loads(ligne)
            except json.JSONDecodeError:
                continue
            ids.add(objet["id"])
    return ids


def ajouter_ligne(objet, chemin):
    """Ajoute un objet en fin de fichier JSONL et force l'écriture sur le disque."""
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with open(chemin, "a", encoding="utf-8") as f:
        f.write(json.dumps(objet, ensure_ascii=False) + "\n")
        f.flush()


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--configuration", default="baseline", help="section de configurations.toml")
    parser.add_argument("--lot", choices=["dev", "test"], default="dev")
    parser.add_argument("--limite", type=int, default=None, help="nombre maximal de questions à traiter")
    parser.add_argument("--pause", type=float, default=50,
                        help="durée minimale (s) par question, pour rester sous 8 000 tokens/min")
    parser.add_argument("--questions", type=Path, default=Path("eval/questions.jsonl"))
    parser.add_argument("--qdrant", type=Path, default=Path("data/processed/qdrant"))
    parser.add_argument("--device", default="mps")
    parser.add_argument("--modele-llm", default=MODELE_PAR_DEFAUT)
    args = parser.parse_args()
    config = charger_configuration(args.configuration)  # avant de consommer du quota : échouer vite

    sortie = Path("eval/reponses") / f"{args.configuration}_{args.lot}.jsonl"
    questions = [q for q in lire_jsonl(args.questions) if q["lot"] == args.lot]
    faits = ids_deja_faits(sortie)
    a_faire = [q for q in questions if q["id"] not in faits]
    if args.limite is not None:
        a_faire = a_faire[:args.limite]
    print(f"{len(faits)} réponses déjà enregistrées dans {sortie} ; {len(a_faire)} questions à traiter.")
    if not a_faire:
        return

    from openai import RateLimitError
    from qdrant_client import QdrantClient
    from sentence_transformers import SentenceTransformer

    modele = SentenceTransformer(config.modele_embedding, device=args.device)
    client_llm = creer_client()
    client_qdrant = QdrantClient(path=str(args.qdrant))
    try:
        index_bm25 = preparer_index_bm25(client_qdrant, config)
        reranker = preparer_reranker(config, args.device)
        for i, q in enumerate(a_faire, start=1):
            debut = time.time()
            passages = rechercher(q["question"], modele, client_qdrant, config,
                                  index_bm25=index_bm25, reranker=reranker)
            try:
                reponse = generer(q["question"], passages, client_llm, args.modele_llm)
            except RateLimitError:
                print("\nQuota Groq atteint (le client a déjà réessayé). Relancer la même commande plus tard :"
                      " les réponses déjà enregistrées seront conservées.")
                break
            latence = time.time() - debut
            ajouter_ligne({
                "id": q["id"], "question": q["question"], "reponse": reponse,
                "passages": [{c: p.get(c) for c in CHAMPS_PASSAGE} for p in passages],
                "modele": args.modele_llm, "k": config.k, "latence_s": round(latence, 2),
                "date": datetime.now().isoformat(timespec="seconds"),
            }, sortie)
            print(f"[{i}/{len(a_faire)}] {q['id']} enregistrée ({latence:.1f} s)")
            attente = args.pause - (time.time() - debut)
            if attente > 0 and i < len(a_faire):
                time.sleep(attente)
    except KeyboardInterrupt:
        print("\nInterrompu : les réponses déjà enregistrées sont conservées.")
    finally:
        client_qdrant.close()
    print(f"Total : {len(ids_deja_faits(sortie))}/{len(questions)} questions du lot {args.lot}.")


if __name__ == "__main__":
    main()
