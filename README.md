# RAGF — RAG d'analyse financière sur le CAC 40

Assistant qui répond à des questions sur des entreprises du CAC 40 à partir de leurs documents
d'enregistrement universel (DEU, PDF de 300 à 500 pages) et de leurs données financières ESEF/XBRL.
Chaque affirmation de la réponse cite le passage qui la justifie, et l'assistant répond qu'il ne sait pas
quand les documents ne contiennent pas l'information. Chaque amélioration est mesurée sur un jeu d'évaluation
annoté à la main.

Toutes les briques (chunking, indexation, BM25, fusion, reranking, prompt, métriques) sont codées à la main,
sans LangChain ni LlamaIndex.

> **État du projet (16 décembre 2026) — semaine 5 sur 8 : amélioration de la recherche**
>
> - ✅ Baseline de bout en bout sur 3 entreprises (TotalEnergies, Engie, LVMH), rapports 2023 à 2025 (9 DEU).
> - ✅ Jeu d'évaluation v1 : 60 questions annotées (42 de réglage, 18 de test mises de côté jusqu'à la fin),
>   métriques codées et testées, score de la baseline mesuré.
> - 🔄 Retrieval avancé : filtres par métadonnées, recherche hybride BM25 + vecteurs et reranker ajoutés et mesurés
>   un par un. **Recall@5 : 37,9 % → 61,1 %.** En cours : chunking structuré et titres de section en tête de chunk.
> - ⏭️ Ensuite : mesurer l'effet sur la qualité des réponses, puis chiffres structurés (routeur + text-to-SQL),
>   passage à 10 entreprises et démo en ligne.

## Résultats

Lot de réglage (42 questions, dont 33 avec des preuves à retrouver). Une seule chose change d'une ligne à
l'autre ; le détail est dans [`eval/ablation.csv`](eval/ablation.csv).

**Recherche** (le bon passage est-il retrouvé ?)

| Configuration | Ce qui change | Recall@5 | Recall@20 | MRR |
|---|---|---|---|---|
| `baseline` | recherche vectorielle seule (bge-m3), top 5 | 0,379 | 0,641 | 0,330 |
| `filtres` | + filtre entreprise / année extrait de la question | 0,439 | 0,672 | 0,365 |
| `filtres_hybride` | + BM25, fusion RRF avec les vecteurs | 0,535 | **0,833** | **0,479** |
| **`rerank_20`** (retenue) | + reranker `bge-reranker-v2-m3` sur les 20 premiers candidats | **0,611** | **0,833** | 0,441 |
| `rerank_30` | reranker sur 30 candidats | 0,626 | 0,818 | 0,427 |

**Qualité des réponses** (mesurée sur la baseline ; à remesurer sur la configuration retenue, voir la suite)

| Exactitude numérique | Fidélité aux sources | Précision des citations | Bonne décision d'abstention | Questions pièges |
|---|---|---|---|---|
| 0,20 | 0,87 (plafond) | 0,48 | 0,81 | 9/9 |

**Ce que montrent les mesures**

- **Diagnostic de départ** : le LLM est fidèle (0,87) mais souvent inexact (0,20). Il n'invente presque rien : il
  répond à partir de mauvais passages ou prend une grandeur voisine (branche au lieu du groupe, ajusté au lieu de
  publié, comptes sociaux au lieu de consolidés). Le goulot d'étranglement est donc la recherche.
- **Filtres** : la part des passages venant du mauvais rapport dans le top 5 passe de 24,8 % à 2,4 %, sans aucune
  question dégradée.
- **BM25 + RRF** : le plus gros gain. Les questions chiffrées en profitent le plus (Recall@20 de 0,53 à 0,82),
  car les libellés exacts des tableaux (« Produits des ventes », « Total actif ») sont mal servis par les vecteurs seuls.
- **Reranker** : Recall@5 +7,6 points ; Recall@20 inchangé, comme attendu (il réordonne les mêmes 20 candidats,
  ce qui sert de contrôle). Mais le MRR baisse, surtout sur les comparaisons : le reranker préfère la prose aux
  tableaux et se laisse prendre aux grandeurs voisines. Il coûte 3,3 s par question (contre ~0,13 s sans).
- **30 candidats au lieu de 20** : gain dans le bruit (une demi-question), 55 % plus lent → non retenu.
- **Prudence** : avec 33 questions à preuves, une question vaut environ 3 points de Recall ; les petits écarts
  ne sont pas significatifs.

## Où en est l'amélioration

Règle suivie : une amélioration à la fois, mesurée avec `run_eval` (gratuit, 2 s) et notée dans
`eval/ablation.csv`. La génération complète (quota LLM) n'est relancée que pour la meilleure configuration.

| # | Étape de la semaine 5 | État | Résultat ou objectif |
|---|---|---|---|
| 0 | Configurations de recherche nommées (`configurations.toml`) | ✅ | comparer des réglages sans modifier le code |
| 1 | Filtres entreprise / année | ✅ | Recall@5 0,379 → 0,439 |
| 2 | Recherche hybride BM25 + vecteurs (RRF) | ✅ | Recall@5 0,535, Recall@20 0,833 |
| 3 | Reranker | ✅ | Recall@5 0,611 (configuration retenue : `rerank_20`) |
| 4 | Chunking structuré (tableaux entiers) et titre de section en tête de chunk | 🔄 en cours | ne plus séparer un libellé de son chiffre ; aider le reranker sur les tableaux |
| 5 | Génération + LLM-juge sur la meilleure configuration | ⏭️ | vérifier que le gain de recherche se traduit en exactitude (baseline : 20 %) |

**Suite du projet**

- **Semaine 6 — chiffres structurés et fiabilité** : routeur (chiffre / texte / mixte), text-to-SQL contrôlé sur
  les faits XBRL (DuckDB), normalisation des unités et des périodes, réduction des erreurs de grandeur voisine.
- **Semaine 7 — passage à l'échelle** : 10 entreprises (≈ 30 DEU), jeu d'évaluation porté à 150 questions,
  LLM-juge validé sur 30 réponses, mesure finale unique sur le lot de test.
- **Semaine 8 — démo** : API FastAPI + interface Streamlit, Docker, déploiement sur Hugging Face Spaces.

## Exemple

```bash
python -m ragf.ask "Quels sont les principaux facteurs de risque cités par LVMH ?" --configuration rerank_20
```

```
Les principaux facteurs de risque identifiés par LVMH se regroupent en trois grandes catégories : ...
- Produits ou communication en inadéquation avec l'image des Maisons [1][4]
- Gestion des talents et perte de compétences stratégiques [1][4]
...
Sources citées :
  [1] lvmh, DEU 2023, p. 149-150 : « Gestion des risques financiers et opérationnels, contrôle interne… »
  [4] lvmh, DEU 2024, p. 25-28 : « … »
```

Sur une question dont la réponse n'est pas dans les documents :

```
❓ Quel est le chiffre d'affaires de Danone en 2024 ?
Je ne trouve pas cette information dans les documents fournis.
```

## Architecture

**Configuration actuelle (`rerank_20`)**

```
question
  │
  ├─► filtres : entreprise et années de rapport tirées de la question (règles)
  │
  ├─► BM25 (tokenisation française)          ─┐
  └─► bge-m3 → Qdrant (filtré)               ─┴─► fusion RRF ─► 20 candidats ─► reranker ─► top 5
                                                                                              │
                                   prompt numéroté (citations [n], abstention) ─► LLM ─► réponse + sources citées
```

| Brique | Choix | Pourquoi |
|---|---|---|
| Extraction des PDF | Docling | tableaux et titres de sections bien extraits |
| Données chiffrées | ESEF / XBRL → DuckDB | chiffres officiels balisés, vérité terrain pour l'évaluation |
| Chunking | taille fixe : 350 mots, recouvrement 35 (chunking structuré en cours) | point de départ simple et mesuré |
| Embeddings | bge-m3 (local) | multilingue, gratuit, tourne sur Mac |
| Base vectorielle | Qdrant (mode local) | filtres par métadonnées (entreprise, année) |
| Recherche lexicale | BM25 (`rank_bm25`), minuscules, sans accents ni mots outils | termes exacts des tableaux financiers |
| Fusion | Reciprocal Rank Fusion (k = 60, 50 candidats par méthode) | combine deux classements sans calibrer leurs scores |
| Reranker | `BAAI/bge-reranker-v2-m3` (cross-encodeur, local) | lit question et passage ensemble : meilleur classement du top 5 |
| LLM | `openai/gpt-oss-120b` via Groq (offre gratuite), température 0 | gratuit ; appel au format OpenAI, donc fournisseur interchangeable |
| Évaluation | scripts maison testés, LLM-juge validé à la main | maîtrise et compréhension de chaque métrique |

**Architecture cible** : un routeur envoie les questions chiffrées vers DuckDB (text-to-SQL contrôlé) et les questions
textuelles vers la recherche hybride ci-dessus.

## Installation

Python 3.11, sur Mac (les embeddings et le reranker utilisent le GPU Apple via `mps`).

```bash
python -m venv ~/venvs/ragf && source ~/venvs/ragf/bin/activate
pip install -e ".[dev]"
```

**Clé d'API du LLM** (gratuite, sur [console.groq.com](https://console.groq.com)). Elle est rangée hors du dépôt :

```bash
mkdir -p ~/.config/ragf
echo "GROQ_API_KEY=ta_cle" > ~/.config/ragf/.env
chmod 600 ~/.config/ragf/.env
```

## Données

Les données ne sont pas versionnées. Structure attendue :

```
data/raw/<entreprise>/<annee>/deu.pdf      DEU, sur le site investisseurs de l'entreprise ou info-financiere.fr (AMF)
data/raw/<entreprise>/<annee>/esef.json    rapport ESEF au format xBRL-JSON (filings.xbrl.org, ou Arelle)
```

## Construire l'index puis interroger

Depuis la racine du dépôt, venv activé, dans l'ordre :

| Étape | Commande | Durée (MacBook Air) | Produit |
|---|---|---|---|
| 1. Conversion des PDF (une seule fois) | `python scripts/convert_deu.py` | ~1 h | `data/interim/docling/` |
| 2. Ingestion | `python -m ragf.ingest` | ~20 s | base DuckDB des faits XBRL, blocs de texte, chunks |
| 3. Embeddings | `python -m ragf.embeddings` | ~55 min | vecteurs bge-m3 des 11 144 chunks |
| 4. Indexation | `python -m ragf.index` | ~10 s | collection Qdrant locale |
| 5. Question | `python -m ragf.ask "…" --configuration rerank_20` | ~15 s (surtout le chargement des modèles) | réponse + sources |

Les réglages de recherche (k, filtres, hybride, reranker) sont des configurations nommées dans
[`configurations.toml`](configurations.toml) ; sans `--configuration`, c'est `baseline`. Une configuration déjà
mesurée ne se modifie plus : on en ajoute une nouvelle. Option `--tous` : afficher aussi les passages non cités.
Chaque commande accepte `--help`.

## Évaluation

Jeu d'évaluation : [`eval/questions.jsonl`](eval/questions.jsonl), 60 questions de 4 types (24 chiffres précis,
12 comparaisons, 12 qualitatives, 12 pièges dont la réponse est absente des documents). Les chiffres attendus
viennent des faits ESEF et ont été vérifiés page par page dans les PDF. Format et conventions :
[`eval/README.md`](eval/README.md). Le lot de test (18 questions) n'est utilisé qu'une fois, à la fin.

| Commande | Mesure | Durée / coût |
|---|---|---|
| `python -m ragf.run_eval --configuration nom` | Recall@5, Recall@20, MRR (ventilés par type de question) | ~2 s, gratuit |
| `python -m ragf.generer_reponses --configuration nom` | réponses du LLM, reprenable | ~35 min, ~200 k tokens |
| `python -m ragf.juge --configuration nom` | fidélité par LLM-juge, reprenable | ~8 min, ~70 k tokens |
| `python -m ragf.noter_reponses --configuration nom` | exactitude, citations, abstention, fidélité, latence | ~1 s, gratuit |

Chaque commande ajoute ou met à jour la ligne de la configuration dans `eval/ablation.csv`.

| Métrique | Ce qu'elle mesure |
|---|---|
| Recall@k | part des preuves annotées retrouvées dans les k premiers passages |
| MRR | rang du premier bon passage (moyenne de 1/rang) |
| Exactitude numérique | chiffre attendu présent dans la réponse (échelle, devise, tolérance 0,5 %) |
| Fidélité | la réponse ne dit que ce que disent les passages cités (LLM-juge, accord 8/10 avec une notation humaine : [`eval/validation_juge.md`](eval/validation_juge.md)) |
| Précision des citations | part des passages cités qui contiennent vraiment une preuve |
| Abstention | « je ne sais pas » à bon escient : questions pièges, sans faux refus |

## Structure du dépôt

```
src/ragf/
  xbrl.py, load_duckdb.py   faits XBRL → base DuckDB
  blocs.py                  DoclingDocument → blocs de texte avec métadonnées (section, page)
  chunks.py, jsonl.py       chunking et lecture/écriture JSONL
  ingest.py                 commande d'ingestion
  embeddings.py, index.py   vecteurs bge-m3 et indexation Qdrant
  configuration.py          lecture des configurations nommées (configurations.toml)
  filtres.py                entreprise et années extraites de la question
  bm25.py, fusion.py        recherche lexicale BM25 et fusion RRF
  reranker.py               reranking par cross-encodeur
  recherche.py              recherche pilotée par la configuration
  generation.py             prompt (citations, abstention) et appel au LLM
  ask.py                    commande question → réponse
  evaluation.py             métriques (fonctions pures, testées)
  run_eval.py, generer_reponses.py, juge.py, noter_reponses.py   commandes d'évaluation
configurations.toml         configurations de recherche nommées
scripts/convert_deu.py      conversion des PDF avec Docling
tests/                      tests unitaires (python -m pytest)
notebooks/                  explorations, une par étape
eval/                       questions, résultats par configuration, tableau d'ablation
NOTES.md                    journal de bord : choix, problèmes rencontrés, résultats
```

## Tests

```bash
python -m pytest
```

## Limites connues

- **Le jeu d'évaluation est petit** (33 questions avec preuves sur le lot de réglage) : une question ≈ 3 points
  de Recall. Il passera à 150 questions en semaine 7.
- **Tableaux découpés par le chunking à taille fixe** : sur quelques questions chiffrées, le libellé et le chiffre
  tombent dans deux chunks différents et restent introuvables (étape 4 en cours).
- **Le reranker préfère la prose aux tableaux** et se laisse prendre aux grandeurs voisines (comptes sociaux au
  lieu de consolidés, résultat ajusté au lieu de publié).
- **La qualité des réponses n'est mesurée que sur la baseline** : l'effet des améliorations de recherche sur
  l'exactitude reste à mesurer (étape 5).
- **Le LLM-juge est indulgent** (c'est le même modèle que le générateur) : la fidélité est un plafond.
- **Offre gratuite de Groq** : 200 000 tokens par jour et par modèle, soit environ une évaluation complète des
  réponses par jour.

Le détail des choix, des problèmes rencontrés et des résultats est dans [`NOTES.md`](NOTES.md).
