"""Métriques de génération calculées sur les réponses enregistrées (aucun appel au LLM).

Usage, depuis la racine du dépôt (venv activé) :
    python -m ragf.noter_reponses                 (configuration « baseline », lot dev)

Entrées : eval/questions.jsonl et eval/reponses/<configuration>_<lot>.jsonl (ragf.generer_reponses).
Pour l'instant : abstention (six catégories, voir evaluation.classer_reponse).
À venir : exactitude numérique, précision des citations.
"""
import argparse
from collections import Counter
from pathlib import Path

from ragf.evaluation import classer_reponse
from ragf.generation import MESSAGE_ABSTENTION
from ragf.jsonl import lire_jsonl

ORDRE = ["piege_abstention", "piege_reponse",
         "reponse_avec_preuves", "faux_refus", "abstention_justifiee", "reponse_sans_preuves"]
BONNE_DECISION = {"piege_abstention", "reponse_avec_preuves", "abstention_justifiee"}


def taux(n, total):
    return f"{n}/{total} ({n / total:.0%})" if total else "-"


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--configuration", default="baseline")
    parser.add_argument("--lot", choices=["dev", "test"], default="dev")
    parser.add_argument("--questions", type=Path, default=Path("eval/questions.jsonl"))
    args = parser.parse_args()

    questions = {q["id"]: q for q in lire_jsonl(args.questions)}
    reponses = lire_jsonl(Path("eval/reponses") / f"{args.configuration}_{args.lot}.jsonl")

    categories = {}
    for r in reponses:
        categories[r["id"]] = classer_reponse(questions[r["id"]], r["passages"], r["reponse"], MESSAGE_ABSTENTION)
    compte = Counter(categories.values())

    print(f"{len(reponses)} réponses ({args.configuration}, lot {args.lot})\n")
    for cat in ORDRE:
        ids = sorted(i for i, c in categories.items() if c == cat)
        print(f"{cat:<22}{compte[cat]:>3}   {' '.join(ids)}")

    n_pieges = compte["piege_abstention"] + compte["piege_reponse"]
    n_completes = compte["reponse_avec_preuves"] + compte["faux_refus"]
    n_incompletes = compte["abstention_justifiee"] + compte["reponse_sans_preuves"]
    print(f"\nPièges : abstention {taux(compte['piege_abstention'], n_pieges)}")
    print(f"Preuves présentes dans les passages : faux refus {taux(compte['faux_refus'], n_completes)}")
    print(f"Preuves absentes ou incomplètes : réponse quand même {taux(compte['reponse_sans_preuves'], n_incompletes)}")
    bonnes = sum(compte[c] for c in BONNE_DECISION)
    print(f"Bonne décision répondre / s'abstenir : {taux(bonnes, len(reponses))}"
          " (avant classement manuel des piege_reponse)")

    a_lire = [r for r in reponses if categories[r["id"]] in ("piege_reponse", "reponse_sans_preuves")]
    if a_lire:
        print("\n--- Réponses à lire (piège non refusé, ou réponse sans les preuves dans les passages) ---")
        for r in a_lire:
            print(f"\n[{r['id']}] {categories[r['id']]} — {r['question']}\n{r['reponse'].strip()}")


if __name__ == "__main__":
    main()
