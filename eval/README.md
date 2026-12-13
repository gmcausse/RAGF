# Jeu d'évaluation

Questions annotées pour mesurer la baseline puis chaque amélioration (tableau `ablation.csv`).

## Fichiers

| Fichier | Rôle |
|---|---|
| `questions.jsonl` | Une question annotée par ligne |
| `ablation.csv` | Un score par configuration testée |
| `reponses/`, `resultats/`, `jugements/` | Réponses du LLM, résultats de recherche et verdicts du juge, par configuration |
| `validation_juge.md` | Validation du LLM-juge de fidélité : 10 cas, accord 8/10 avec l'humain |

## Format d'une question

```json
{"id": "q001", "type": "chiffre", "lot": "dev",
 "question": "Quel est le montant des produits des ventes de TotalEnergies pour l'exercice 2024 ?",
 "preuves": [{"element": "produits des ventes 2024",
              "sources": [{"entreprise": "totalenergies", "annee_rapport": 2024, "pages": [57, 336, 360, 364, 455, 469]},
                          {"entreprise": "totalenergies", "annee_rapport": 2025, "pages": [58, 351, 453, 469]}]}],
 "valeurs": [{"libelle": "produits des ventes 2024", "valeur": 195610, "unite": "MUSD", "tolerance": 0.005}],
 "elements_cles": [], "abstention_attendue": false, "a_verifier": false, "notes": "..."}
```

| Champ | Sens | Utilisé par |
|---|---|---|
| `type` | `chiffre`, `comparaison`, `qualitatif` ou `piege` | ventilation des scores |
| `lot` | `dev` (réglages) ou `test` (mesure finale uniquement) | toutes les métriques |
| `preuves` | Ce qu'il faut retrouver pour répondre : **une preuve par information nécessaire** | Recall@k, MRR, précision des citations |
| `preuves[].sources` | Endroits **alternatifs** où trouver cette information (un même chiffre peut être dans plusieurs DEU) | idem |
| `valeurs` | Chiffres attendus, dans l'unité indiquée. `derivee: true` = valeur calculée (écart, variation, %), exclue du score principal d'exactitude : elle teste l'arithmétique du LLM, pas le RAG | exactitude numérique |
| `elements_cles` | 3 ou 4 idées qui doivent figurer dans une réponse qualitative | complétude (LLM-juge) |
| `abstention_attendue` | `true` pour les questions pièges | abstention |
| `a_verifier` | `true` tant qu'une annotation n'a pas été relue à la main | `run_eval.py` refuse ces questions |

## Conventions

- **`pages` = position de la page dans le fichier PDF** (1 = première page du fichier), **pas le numéro imprimé** en bas de page. C'est la convention de Docling, donc celle de `page_debut` / `page_fin` dans les chunks. Écart constaté : Engie et LVMH, position = numéro imprimé + 2 ; TotalEnergies, + 0.
- **Unités** : millions dans la devise de publication, `MUSD` (TotalEnergies) ou `MEUR` (Engie, LVMH). `montant` de DuckDB / ESEF est en unités : diviser par 10⁶. Autres unités possibles : `%`, `EUR` (par action), `personnes`, `Mt CO2e`, etc.
- **`tolerance`** : écart relatif accepté. 0,005 (0,5 %) accepte « 195,6 Md$ » pour 195 610 M$, mais pas le chiffre d'une autre année.
- **Comparatifs** : un chiffre de l'exercice N figure aussi dans le DEU N+1 → les deux DEU sont des sources alternatives de la même preuve. Les chiffres retraités sont signalés dans `notes`.

## Règle de pertinence d'une page

> Une page est pertinente si l'on peut répondre à la question **avec elle seule** : bon chiffre, bonne année, et un libellé qui désigne clairement la quantité demandée (ou son équivalent exact).

Exclues en conséquence :
- tableaux de **variation des capitaux propres** (ligne « Résultat net » dont la part du groupe n'apparaît que par l'en-tête de colonne) ;
- **sous-périmètres** qui ont la même valeur que le total (ex. « CA net provenant d'activités à fort impact climatique ») ;
- **coïncidences** (autre grandeur qui a le même montant).

Incluses : chiffres clés, comptes consolidés, notes annexes, rapport d'activité, tableaux de durabilité ou de taxonomie qui donnent la grandeur avec un libellé clair (ex. « Chiffre d'affaires net »), graphiques avec libellé et année explicites.

La règle est fixée **avant** de mesurer la baseline : on ne modifie pas une annotation après avoir vu un score.

## Métriques

**Recherche** (sans LLM, gratuites) — sur les questions qui ont des preuves :
- un chunk est **pertinent** pour une preuve s'il a la bonne entreprise, la bonne année de rapport, et si `[page_debut, page_fin]` contient une page d'une de ses sources ;
- **Recall@k** : part des preuves dont au moins un chunk pertinent est dans le top-k (moyenne par question). Mesuré à k = 5 (ce que voit le LLM) et k = 20 (ce qu'un reranker pourrait récupérer) ;
- **MRR** : 1 / rang du premier chunk pertinent parmi les 20 premiers (0 s'il n'y en a pas), en moyenne. Colonne `mrr` d'`ablation.csv`.

**Génération** (avec LLM, coûteuses) :
- **abstention** : hallucinations (réponse à une question piège) et faux refus (abstention alors que la réponse est dans les passages), comptés séparément. Une réponse qui **corrige une prémisse fausse** sans l'accepter compte comme une réussite ;
- **exactitude numérique** : chiffres extraits de la réponse, normalisés, comparés aux `valeurs` avec la tolérance ;
- **précision des citations** : part des passages cités (`numeros_cites`) qui sont pertinents ;
- **fidélité** (LLM-juge) : chaque affirmation est appuyée par les passages cités. Juge validé à la main sur une dizaine de cas.

Exactitude ≠ fidélité : une réponse peut être fidèle mais fausse (mauvais passage retrouvé → problème de recherche) ou exacte mais infidèle (le LLM répond de mémoire → problème de génération).

## Lots

- Les 10 questions pilotes (q001-q010) sont toutes en `dev` : elles servent à mettre au point `run_eval.py`.
- Parmi les questions suivantes, 18 (30 % du total de 60) sont tirées au hasard en `test`, en gardant la même proportion de chaque type (tirage stratifié par type, graine `20261201` : 7 chiffres, 4 comparaisons, 4 qualitatives, 3 pièges).
- **Le lot `test` n'est utilisé qu'une fois, à la fin.** On ne règle jamais un prompt, un chunking ou un paramètre en regardant ses résultats.

## Coût (quota Groq gratuit)

Une question ≈ 5 500 tokens ; quota : 8 000 tokens/min, 200 000 tokens/jour → ~1 question/min, ~35/jour. Les métriques de recherche ne coûtent rien. Les réponses générées sont enregistrées sur disque : les métriques se recalculent sans nouvel appel, et une évaluation interrompue reprend où elle s'était arrêtée.
