"""Pose une question au RAG en ligne de commande : réponse du LLM + sources citées.

Usage, depuis la racine du dépôt (venv activé) :
    python -m ragf.ask "Quels sont les principaux facteurs de risque cités par LVMH ?"
    python -m ragf.ask "..." --configuration filtres   (réglages de configurations.toml)
    python -m ragf.ask "..." --tous                    (afficher aussi les passages non cités)

Prérequis : chunks, embeddings et collection Qdrant construits (ragf.ingest, ragf.embeddings,
ragf.index). Un seul programme à la fois peut ouvrir le dossier
Qdrant : fermer le client d'un notebook avant de lancer la commande.
"""
import argparse
import time
from pathlib import Path

from ragf.configuration import charger_configuration
from ragf.generation import MESSAGE_ABSTENTION, MODELE_PAR_DEFAUT, creer_client, generer, numeros_cites
from ragf.recherche import preparer_index_bm25, preparer_reranker, rechercher


def decrire_source(n: int, passage: dict) -> str:
    """Une ligne lisible pour le passage n : entreprise, année du DEU, pages, début du texte."""
    pages = f"p. {passage['page_debut']}"
    if passage["page_fin"] != passage["page_debut"]:
        pages = f"p. {passage['page_debut']}-{passage['page_fin']}"
    debut = " ".join(passage["texte"].split()[:18])
    return f"[{n}] {passage['entreprise']}, DEU {passage['annee_rapport']}, {pages} : « {debut}… »"


def lignes_sources(passages: list[dict], numeros: list[int]) -> tuple[list[str], list[int]]:
    """Lignes des sources citées, dans l'ordre des citations, et numéros cités qui n'existent pas.

    Un numéro invalide (ex. [7] avec 5 passages) signale une citation inventée par le LLM.
    """
    lignes, invalides = [], []
    for n in numeros:
        if 1 <= n <= len(passages):
            lignes.append(decrire_source(n, passages[n - 1]))  # [1] = passages[0]
        else:
            invalides.append(n)
    return lignes, invalides


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("question")
    parser.add_argument("--tous", action="store_true", help="afficher aussi les passages non cités")
    parser.add_argument("--configuration", default="baseline", help="section de configurations.toml")
    parser.add_argument("--qdrant", type=Path, default=Path("data/processed/qdrant"))
    parser.add_argument("--device", default="mps", help="mps (GPU du Mac) ou cpu")
    parser.add_argument("--modele-llm", default=MODELE_PAR_DEFAUT)
    args = parser.parse_args()
    config = charger_configuration(args.configuration)

    from qdrant_client import QdrantClient
    from sentence_transformers import SentenceTransformer

    t0 = time.time()
    print("Chargement du modèle d'embedding et de l'index…")
    modele_emb = SentenceTransformer(config.modele_embedding, device=args.device)
    client_llm = creer_client()
    client_qdrant = QdrantClient(path=str(args.qdrant))
    try:
        index_bm25 = preparer_index_bm25(client_qdrant, config)
        reranker = preparer_reranker(config, args.device)
        t1 = time.time()
        passages = rechercher(args.question, modele_emb, client_qdrant, config,
                              index_bm25=index_bm25, reranker=reranker)
        t2 = time.time()
        reponse = generer(args.question, passages, client_llm, args.modele_llm)
        t3 = time.time()
    finally:
        client_qdrant.close()

    print(f"\n❓ {args.question}\n\n{reponse}\n")

    if reponse.strip() == MESSAGE_ABSTENTION:
        print("(abstention : les passages trouvés ne contiennent pas la réponse)")
    else:
        lignes, invalides = lignes_sources(passages, numeros_cites(reponse))
        print("Sources citées :" if lignes else "⚠️ Aucune source citée dans la réponse.")
        for ligne in lignes:
            print(f"  {ligne}")
        if invalides:
            print(f"⚠️ Citations vers des passages inexistants : {invalides}")

    if args.tous:
        print("\nTous les passages envoyés au LLM :")
        for n, passage in enumerate(passages, start=1):
            print(f"  {decrire_source(n, passage)}  (score {passage['score']:.3f})")

    print(f"\n⏱ chargement {t1 - t0:.1f} s, recherche {t2 - t1:.1f} s, génération {t3 - t2:.1f} s "
          f"(modèle {args.modele_llm}, configuration « {config.nom} », k = {config.k})")


if __name__ == "__main__":
    main()
