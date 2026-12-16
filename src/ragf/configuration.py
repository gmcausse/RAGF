"""Configurations de recherche nommées : tous les réglages de la recherche au même endroit.

Une configuration a un nom (« baseline », « filtres »…) qui sert partout :
    configurations.toml                              ses réglages, dans la section [nom]
    eval/ablation.csv                                la ligne de ses scores
    eval/resultats|reponses|jugements/<nom>_<lot>.jsonl
Comparer deux variantes = ajouter une section au TOML et relancer run_eval, sans toucher au code.
Une configuration déjà mesurée ne se modifie plus : on en crée une nouvelle.
"""
import tomllib
from dataclasses import MISSING, dataclass, fields
from pathlib import Path

FICHIER_CONFIGURATIONS = Path("configurations.toml")


@dataclass(frozen=True)  # frozen : une configuration ne change pas en cours de route
class ConfigRecherche:
    nom: str
    # Obligatoires, sans valeur par défaut : ils définissent l'index interrogé. Changer un défaut
    # ne doit jamais modifier en silence une configuration déjà mesurée.
    collection: str           # collection Qdrant ; son nom porte le découpage (naif_350_35__bge-m3)
    modele_embedding: str     # doit être celui qui a construit la collection, sinon les vecteurs ne se comparent pas
    k: int                    # nombre de passages envoyés au LLM
    # Améliorations de la semaine 5, désactivées par défaut.
    filtres_metadonnees: bool = False   # étape 1 : entreprise et année tirées de la question
    hybride: bool = False               # étape 2 : BM25 + vecteurs, fusion RRF
    reranker: str | None = None         # étape 3 : nom du modèle, ex. "BAAI/bge-reranker-v2-m3"
    n_candidats: int = 30               # étape 3 : nombre de candidats de la première étape réordonnés

    def __post_init__(self):
        if self.k < 1:
            raise ValueError(f"configuration « {self.nom} » : k doit être ≥ 1 (reçu {self.k})")
        if self.reranker and self.n_candidats < self.k:
            raise ValueError(f"configuration « {self.nom} » : n_candidats ({self.n_candidats}) "
                             f"doit être ≥ k ({self.k}) : tous les passages envoyés au LLM doivent être réordonnés")

    def description(self) -> str:
        """Résumé lisible, écrit dans la colonne « recherche » d'ablation.csv."""
        morceaux = ["hybride BM25 + vectorielle (RRF)" if self.hybride else "vectorielle (Qdrant cosinus)"]
        if self.filtres_metadonnees:
            morceaux.append("filtres entreprise/année")
        if self.reranker:
            morceaux.append(f"reranker {self.reranker} sur {self.n_candidats} candidats")
        return " + ".join(morceaux)


def charger_configuration(nom: str, chemin: Path = FICHIER_CONFIGURATIONS) -> ConfigRecherche:
    """Lit la section [nom] du fichier TOML et la vérifie.

    Un réglage inconnu (faute de frappe) ou manquant est une erreur : sinon « hybirde = true »
    mesurerait la baseline sous le nom d'une autre configuration, sans aucun message.
    """
    with open(chemin, "rb") as f:  # tomllib lit un fichier ouvert en binaire
        toutes = tomllib.load(f)
    if nom not in toutes:
        raise ValueError(f"configuration « {nom} » absente de {chemin} ; disponibles : {', '.join(toutes)}")
    reglages = toutes[nom]

    champs = [c for c in fields(ConfigRecherche) if c.name != "nom"]
    connus = {c.name for c in champs}
    obligatoires = {c.name for c in champs if c.default is MISSING}
    inconnus = set(reglages) - connus
    manquants = obligatoires - set(reglages)
    if inconnus or manquants:
        raise ValueError(f"[{nom}] dans {chemin} : réglages inconnus {sorted(inconnus)}, "
                         f"manquants {sorted(manquants)} ; réglages possibles : {sorted(connus)}")
    return ConfigRecherche(nom=nom, **reglages)
