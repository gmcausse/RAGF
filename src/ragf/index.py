"""Indexation des chunks et de leurs vecteurs dans Qdrant (mode local).

Une collection par couple (configuration de chunks, modèle d'embedding), par exemple
naif_350_35__bge-m3. Chaque point Qdrant = un chunk :
    id       entier unique sur toute la collection (Qdrant n'accepte qu'un entier ou un UUID)
    vector   le vecteur bge-m3 du chunk (1 024 dimensions, normalisé)
    payload  le chunk complet : id lisible ("engie_2024_c00012"), texte, entreprise, année, pages, sections

Usage, depuis la racine du dépôt (venv activé), une fois les embeddings calculés :
    python -m ragf.index

Qdrant en mode local = un simple dossier (data/processed/qdrant/), sans serveur. Un seul programme à la
fois peut l'ouvrir : fermer le client du notebook avant de lancer la commande, et inversement.
"""
import argparse
import time
from pathlib import Path

from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

from ragf.embeddings import charger_embeddings
from ragf.jsonl import lire_jsonl


def construire_points(chunks: list[dict], vecteurs, premier_id: int) -> list[PointStruct]:
    """Un point Qdrant par chunk : identifiant entier, vecteur, et le chunk complet en payload.

    Les identifiants vont de premier_id à premier_id + len(chunks) - 1.
    """

    points = []
    for numero, (chunk, vecteur) in enumerate(zip(chunks, vecteurs, strict=True), start=premier_id):
        points.append(PointStruct(id=numero, vector=vecteur.tolist(), payload=chunk))
    return points


def creer_collection(client: QdrantClient, nom: str, dimension: int) -> None:
    """(Re)crée une collection vide : vecteurs de `dimension` composantes, similarité cosinus.

    Une collection existante du même nom est supprimée : on réindexe toujours de zéro,
    comme la base DuckDB, pour ne jamais garder de vieux points.
    """
    if client.collection_exists(nom):
        client.delete_collection(nom)
    client.create_collection(nom, vectors_config=VectorParams(size=dimension, distance=Distance.COSINE))


def indexer(client: QdrantClient, nom_collection: str, dossier_chunks, dossier_embeddings,
            taille_paquet: int = 256) -> dict[str, int]:
    """Indexe tous les DEU dans une nouvelle collection. Renvoie {nom du DEU: nombre de points}.

    Les identifiants Qdrant forment un compteur global d'un DEU à l'autre (0 à N-1) : avec une
    numérotation par DEU, chaque DEU écraserait le précédent (upsert = remplacement).
    """
    noms = [chemin.stem for chemin in sorted(Path(dossier_chunks).glob("*.jsonl"))]
    if not noms:
        raise FileNotFoundError(f"aucun fichier de chunks dans {dossier_chunks}")

    # La dimension est lue sur les vecteurs eux-mêmes : rien à changer si on change de modèle
    _, vecteurs = charger_embeddings(dossier_embeddings, noms[0])
    creer_collection(client, nom_collection, dimension=vecteurs.shape[1])

    resultats = {}
    prochain_id = 0
    for nom in noms:
        chunks = lire_jsonl(Path(dossier_chunks) / f"{nom}.jsonl")
        ids, vecteurs = charger_embeddings(dossier_embeddings, nom)
        # Garde-fou : les vecteurs doivent correspondre aux chunks, dans le même ordre
        if ids != [chunk["id"] for chunk in chunks]:
            raise ValueError(f"{nom} : les embeddings ne correspondent pas aux chunks (recalculer les embeddings)")

        points = construire_points(chunks, vecteurs, premier_id=prochain_id)
        # Envoi par paquets : une seule requête de plusieurs milliers de points serait lourde
        for debut in range(0, len(points), taille_paquet):
            client.upsert(nom_collection, points=points[debut:debut + taille_paquet], wait=True)

        resultats[nom] = len(points)
        prochain_id += len(points)

    return resultats


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--embeddings", type=Path,
                        default=Path("data/processed/embeddings/naif_350_35__bge-m3"))
    parser.add_argument("--chunks", type=Path, default=Path("data/interim/chunks/naif_350_35"))
    parser.add_argument("--qdrant", type=Path, default=Path("data/processed/qdrant"))
    args = parser.parse_args()

    # La collection porte le nom du dossier d'embeddings : configuration de chunks + modèle
    nom_collection = args.embeddings.name
    print(f"Collection {nom_collection} dans {args.qdrant}")

    t0 = time.time()
    client = QdrantClient(path=str(args.qdrant))
    try:
        resultats = indexer(client, nom_collection, args.chunks, args.embeddings)
        total = client.count(nom_collection, exact=True).count
    finally:
        client.close()  # libère le verrou du dossier local

    for nom, n in resultats.items():
        print(f"  {nom:22}{n:>6} points")
    print(f"Total : {total} points (attendu {sum(resultats.values())}), en {time.time() - t0:.0f} s.")


if __name__ == "__main__":
    main()
