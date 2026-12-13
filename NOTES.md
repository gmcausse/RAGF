# Journal de bord

## Semaine 1 : Fondations (du 9 au 11 oct. 2026)

### Ce que j'ai fait
- Dépôt initialisé.
- Téléchargement des DEU et fichiers ESEF de 3 entreprises (TotalEnergies, Engie, LVMH) de 2023 à 2025.
- Lecture d'un DEU pour repérer les informations importantes.
- Notebook 1 : recherche vectorielle (bge-m3) vs BM25 sur un mini corpus.


### Ce que j'ai appris
- Repérer les informations importantes dans un DEU.


### Choix
- On prend les exercices 2023, 2024 et 2025 pour se concentrer sur les plus récents.

### Problèmes rencontrés
- je n'ai pas trouvé l'esef 2025 de LVMH en format json.


### Questions

### Prochaine semaine


## Semaine 2 (du 12 au 18 oct. 2026)

### Ce que j'ai fait
- Notebook 2 : exploration des fichiers ESEF (xBRL-JSON) et vérification de chiffres avec le PDF.
- Conversion du DEU Engie 2024 avec Docling (~400 s pour 526 pages, JSON de 46 Mo).
- Notebook 3 : exploration de la sortie Docling (inventaire, titres, tableaux, pages).
- Script `scripts/convert_deu.py` : conversion des 9 DEU (~6 min par DEU, ~12 min pour TotalEnergies), 0 échec.
- xBRL-JSON de LVMH 2025 généré avec Arelle (`arelleCmdLine --plugins saveLoadableOIM`) : 697 faits,
  même structure que les fichiers de filings.xbrl.org (documentInfo, champs des faits, périodes, valeurs,
  préfixe `LVM:`). Seule différence : le format des identifiants de faits (`f1__s1__3__5` au lieu de `tag_…`),
  donc ne jamais s'appuyer sur l'id pour dédoublonner. CA 2024 = 84 683 M€ comme dans le rapport 2024.

### Ce que j'ai appris

**ESEF / XBRL (notebook 2)**
- Un fait = une valeur + son contexte : concept, entité, période, unité, `decimals`, axes éventuels.
  Engie 2024 : 665 faits, dont 243 ventilations (avec axe) et 150 blocs de texte HTML sans unité.
- Les valeurs sont des chaînes en unités (`"73812000000.0"`) ; `decimals: -6` = précision au million.
- Périodes : la fin d'une durée est exclusive (`2024-01-01/2025-01-01` = exercice 2024) et un instant
  `2025-01-01` = bilan au 31/12/2024. Fonction `exercice()` : recule d'un jour avant de prendre l'année.
- Chaque rapport contient des comparatifs : N-1 (Engie), N-1 et N-2 (LVMH, TotalEnergies).
  Un même chiffre apparaît dans 2 ou 3 fichiers.
- Doublons dans un même fichier : `ProfitLoss` 4 fois chez Engie 2024 (un par état financier),
  toujours avec la même valeur (272 -> 257 totaux après dédoublonnage).
- Le total est le fait sans axe ; deux faits avec des axes différents ne sont pas des doublons.
- Devises : TotalEnergies en USD, Engie et LVMH en EUR.
- Concepts : CA = `Revenue` (Engie, LVMH) ou `RevenueFromContractsWithCustomers` (TotalEnergies).
  Préfixes d'extension (`ENGI:`, `LVM:`, `tot:`) ; celui d'Engie change selon l'année (`engie:` en 2023 et 2025, `ENGI:` en 2024).
- Valeurs qui changent entre rapports : vrai retraitement (BPA dilué 2023 Engie : 0,87 € puis 0,88 €)
  ou changement de signe (minoritaires LVMH 2022-2023 : négatif puis positif, même valeur absolue).
- La dette nette n'est pas balisée (indicateur alternatif) : réponse à chercher dans le texte des DEU.
- Quelques faits `xbrl:note` sans période. En pandas, un vide se teste avec `pd.isna()`, pas `is None`.

**Docling (notebook 3)**
- Pipeline : modèle de mise en page (zones étiquetées) + texte natif du PDF + TableFormer pour les tableaux
  + reconstruction de l'ordre de lecture.
- Pages : Docling utilise l'index du fichier PDF, pas le numéro imprimé (décalage de 2 chez Engie 2024,
  pas forcément constant).
- Inventaire Engie 2024 : 4485 textes, 1976 éléments de liste, 1959 titres, 463 tableaux, 366 images,
  102 notes de bas de page, 8 `document_index`. Aucun `page_header` / `page_footer` dans le contenu principal.
- Tous les titres sortent au niveau 1 : la hiérarchie n'est pas détectée.
- Compte de résultat consolidé (p. 339) extrait sans erreur. CA 2024 = 73 812 M€ = valeur ESEF ;
  BPA dilué 2023 = 0,88 € = valeur retraitée de l'ESEF 2024.
- Format des nombres : négatifs entre parenthèses, virgule décimale, « - » = zéro,
  espace normale comme séparateur des milliers chez Engie (accepter aussi `\xa0` et `\u202f`).
- Les colonnes des tableaux sont des dates (« 31 déc. 2024 ») : même logique durée/instant que l'ESEF.
- Capitaux propres p. 342-343 : deux tableaux complets (mouvements 2023 et 2024), en-têtes répétés.
- En-têtes et pieds de page : presque tous rangés dans la couche furniture (`page_footer` 205x,
  `page_header` par dizaines). Mais certains fuient dans le contenu principal en `text`
  (ex. p. 364 : « 6 Informations financières Comptes consolidés »).
- Les bandeaux de page donnent le chapitre de chaque page (« Comptes consolidés » / « Comptes sociaux ») :
  source possible pour la métadonnée de périmètre.
- Des phrases légitimes se répètent aussi (« Liste des actions permettant la mise en œuvre des politiques : » 18x) :
  on ne peut pas filtrer un `text` sur le seul critère de répétition.

### Choix

**Table DuckDB des faits**
- Colonnes : entreprise, année du rapport, exercice calculé depuis la période, type de période
  (durée/instant), concept, montant, unité, decimals, axes, rapport source.
- Exercice calculé depuis la période de chaque fait, jamais depuis le nom du dossier.
- Dédoublonnage : garder la valeur du rapport le plus récent (intègre les retraitements).
- Totaux (sans axe) séparés des ventilations ; faits textuels (sans unité, `xbrl:note`) écartés ou isolés.
- Unité gardée telle quelle (USD ou EUR), sans conversion.
- Table de correspondance des concepts : 5-6 concepts clés maintenant, complète en semaine 6.

**Docling**
- Sans OCR (PDF natifs), TableFormer en mode ACCURATE.
- Stocker les deux numéros de page (index du fichier et numéro imprimé).
- Section d'un bloc = dernier titre numéroté ou « NOTE n », chemin construit avec une pile
  (ex. 6.2.2 > NOTE 14 > 14.3.1). Les titres non numérotés restent dans le texte du bloc.
- Métadonnée de périmètre consolidé / social (sections 6.2 et 6.4 chez Engie).
- Exclure les `document_index` (sommaires, tables de concordance).
- Conversion sur le Mac pour 3 entreprises (~7 min par DEU) ; Colab ou Kaggle pour passer à 10.

### Problèmes rencontrés
- ESEF 2025 de LVMH absent de filings.xbrl.org : xBRL-JSON à générer avec Arelle depuis le ZIP AMF.
- Nom de sortie écrit en dur dans le script Docling : le test a été écrasé. Le nom sera construit
  depuis le PDF d'entrée.
- Script lancé avec `python` sans venv activé : `exit 1` immédiat.
- Faux titres : intertitres génériques (DESCRIPTION, CHIFFRES CLÉS), chiffres (« 32% »),
  noms d'administrateurs, bandeaux de chapitre répétés (« État de durabilité et plan de vigilance »).
- Numérotation qui repart à zéro dans les notes annexes (NOTE 1 > 1.1) : collision avec les chapitres 1.x.
- Ordre de lecture parfois faux en double colonne (p. 35, 375, 391) : quelques blocs auront une section erronée.
- Deux comptes de résultat : consolidé (p. 339) et social ENGIE SA (p. 454).
- Unité du tableau non valable pour toutes les lignes (BPA en euros sous « En millions d'euros »).
- Mots coupés en fin de ligne (« super- subordonnés ») : impact sur BM25.
- Docling : 75 avertissements « cells … dropped from the table » sur les 8 DEU convertis.
  Un tableau peut perdre une cellule (parfois un chiffre) : les chiffres de référence viennent de l'XBRL.

### Questions
- Les tableaux sur deux pages ont-ils toujours leurs en-têtes chez LVMH et TotalEnergies ?
- Numéros de page de Docling vérifiés à la main sur 3 paragraphes (p. 36, 364, 397) : <à confirmer>
- Combien de bandeaux de page fuient dans le contenu principal en tant que `text` ?

### Prochaine semaine


## Semaine 3 (19 au 25 oct. 2026)

### Ce que j'ai fait
- Schéma de la base DuckDB conçu : table `faits_bruts` (toutes les versions) + vue `faits` (version la plus récente).
- Module `src/ragf/xbrl.py` : `exercice()`, `type_periode()`, `aplatir()`, `charger()`.
- Module `src/ragf/load_duckdb.py` : `charger_tous()` (9 xBRL-JSON concaténés) et `construire_base()`.
- Base `data/processed/ragf.duckdb` : 5 233 faits numériques dans `faits_bruts`, 3 142 faits uniques dans `faits`.
- Requête test « CA de TotalEnergies, exercice 2024 » : 2 lignes dans `faits_bruts` (rapports 2024 et 2025),
  1 seule dans `faits` (rapport 2025) = 214 550 M$.
- Audit des faits dont la valeur change d'un rapport à l'autre : 7 cas (voir « Problèmes rencontrés »).


**Vérification de 10 chiffres XBRL contre les PDF** (vue `faits` comparée au DEU du rapport source,
pages = index du fichier PDF) : 10/10 identiques en valeur absolue.

| # | Entreprise | Indicateur (concept XBRL) | Exercice | Vue `faits` | DEU (rapport, page) | Ce qu'on teste |
|---|---|---|---|---|---|---|
| 1 | Engie | Chiffre d'affaires (`Revenue`) | 2024 | 73 812 M€ (r. 2025) | 73 812 (DEU 2024, p. 339) | cas de base |
| 2 | Engie | BPA dilué (`DilutedEarningsLossPerShare`) | 2023 | 0,88 € (r. 2024) | 0,88 (DEU 2024, p. 339) | retraitement (0,87 dans le r. 2023) |
| 3 | TotalEnergies | Chiffre d'affaires (`RevenueFromContractsWithCustomers`) | 2024 | 214 550 M$ (r. 2025) | 214 550 « en millions de dollars » (DEU 2025, p. 453) | devise USD, concept différent |
| 4 | TotalEnergies | Résultat net part du groupe (`ProfitLossAttributableToOwnersOfParent`) | 2025 | 13 127 M$ (r. 2025) | 13 127 (DEU 2025, p. 453) | exercice N le plus récent |
| 5 | TotalEnergies | Dividende proposé par action | 2024 | 3,22 €/action (r. 2024) | 3,22 € par action (DEU 2024, p. 642) | unité EUR/action chez un groupe en USD |
| 6 | Engie | Total actif (`Assets`, instant) | 31/12/2024 | 189 544 M€ (r. 2025) | 189 544 (DEU 2025, p. 357) | instant au 1er janvier, comparatif |
| 7 | Engie | Trésorerie et équivalents (`CashAndCashEquivalents`, instant) | 31/12/2025 | 14 507 M€ (r. 2025) | 14 507 (DEU 2025, p. 357) | bilan de l'exercice N |
| 8 | LVMH | Ventes (`Revenue`) | 2025 | 80 807 M€ (r. 2025) | 80 807 (DEU 2025, p. 321) | fichier généré par Arelle |
| 9 | LVMH | Résultat des minoritaires (`ProfitLossAttributableToNoncontrollingInterests`) | 2023 | +778 M€ (r. 2025) | (778) au compte de résultat (DEU 2025, p. 338) | signe |
| 10 | LVMH | Impôt payé (`IncomeTaxesPaidRefund`) | 2024 | +5 790 M€ (r. 2025) | (5 790) au tableau des flux (DEU 2025, p. 342) | signe |

Constats :
- Signes (cas 9 et 10) : le PDF présente ces montants entre parenthèses (ce sont des déductions dans le tableau),
  alors que le concept XBRL a sa propre convention (« impôt payé » positif = impôt versé ; « part des minoritaires »
  positif = bénéfice revenant aux minoritaires). Le signe XBRL ne suit donc pas la présentation du PDF.
  Le rapport 2025 de LVMH respecte la convention du concept ; les rapports 2023 et 2024 recopiaient le signe
  du tableau → erreurs de balisage, que la règle « rapport le plus récent » corrige.
  Pour l'évaluation : comparer les valeurs absolues, ou formuler la réponse avec le sens (« impôt payé de 5 790 M€ »).
- LVMH appelle son chiffre d'affaires « Ventes » dans les comptes consolidés (concept `Revenue`), « Chiffre
  d'affaires » ailleurs : synonymes à gérer pour la recherche (BM25) et la table de correspondance.
- Le dividende par action de TotalEnergies n'existe que dans le rapport de son exercice (2024) : pas de comparatif.

**Blocs JSONL des DEU** (`src/ragf/blocs.py`) :
- `niveau_titre()` (formats : 14.3.1, 2.1., 14.1.1.3Prêts, 1., NOTE 14, Note 1), `empiler()` (pile des sections),
  `retirer_controles()` / `nettoyer()`, `extraire_blocs()`, `filtrer_parasites()`, `ecrire_jsonl()`, `construire_blocs()`.
- Un bloc = {id, entreprise, annee_rapport, type (texte/tableau), section (« NOTE 14 > 14.2 > 14.2.1 »), page, texte}.
  Tableaux en Markdown.
- Résultat : 9 fichiers `data/interim/blocs/<entreprise>_<annee>.jsonl`, de 4 479 (LVMH 2023) à 12 210 blocs
  (TotalEnergies 2025), 1 à 2 % de blocs sans section.

**Commande unique** : `python -m ragf.ingest` reconstruit la base DuckDB et les 9 JSONL (19 s) et affiche
un rapport de qualité (faits par entreprise ; blocs, tableaux, part sans section, sections par DEU).
La conversion Docling reste à part (`scripts/convert_deu.py`, ~1 h, seulement si les PDF changent).

**Tests** : 30 tests unitaires (`python -m pytest`).

### Ce que j'ai appris

**Python / pandas**
- Ne pas confondre format d'entrée et format de sortie : `fait["value"]` (clé du JSON) ≠ `df["valeur"]` (ma colonne).
- La variable d'une boucle `for` survit à la boucle et garde sa dernière valeur : l'utiliser après la boucle
  donne un bug silencieux (même montant recopié sur toutes les lignes).
- `pd.DataFrame(liste)` construit un tableau à partir de lignes (dictionnaires) ;
  `pd.concat(liste, ignore_index=True)` empile des tableaux déjà faits.
- `df[masque]` crée un nouveau DataFrame : il faut écrire `df = df[...]` pour garder le résultat.
- `.apply(fonction)` applique une fonction ligne par ligne à une colonne.
- Un notebook garde en mémoire la version d'un module déjà importé : `%load_ext autoreload` + `%autoreload 2`.
- Un chemin relatif dépend du dossier courant : pas de chemin en dur dans un module, on le passe en paramètre.
- `json.dumps(..., sort_keys=True)` : une représentation canonique, pour que les mêmes axes donnent toujours
  le même texte (sinon le dédoublonnage les verrait comme deux faits différents).

**SQL / DuckDB**
- Requête de lecture : `SELECT` (colonnes) / `FROM` (table) / `WHERE` (conditions sur les lignes).
- Les valeurs sont comparées caractère par caractère : 'totalenergies' ≠ 'totalenergie', « CA » n'existe pas
  (seuls les noms XBRL sont stockés). Texte entre apostrophes, nombres sans.
- `NULL` : dans une comparaison, `axes = NULL` ne renvoie rien (sans erreur) → toujours `axes IS NULL`.
  Dans un regroupement (`GROUP BY`, `PARTITION BY`), tous les `NULL` forment un même groupe.
- `CREATE TABLE ... AS SELECT ... FROM df` lit directement un DataFrame pandas par son nom de variable.
- `CAST(colonne AS INTEGER)` force un type. Liste explicite des colonnes plutôt que `SELECT *`.
- `ROW_NUMBER() OVER (PARTITION BY clé ORDER BY annee_rapport DESC)` numérote les versions d'un fait ;
  `QUALIFY ... = 1` garde la plus récente.
- Une vue (`VIEW`) est une requête enregistrée : pas de copie des données, toujours à jour.
- `GROUP BY` + `HAVING` : `WHERE` filtre les lignes avant le regroupement, `HAVING` filtre les groupes après.
- Une connexion DuckDB non fermée garde la base en mémoire dans le notebook : utiliser `with duckdb.connect(...) as con:`.

**Données**
- TotalEnergies publie en USD mais verse son dividende en euros (`iso4217:EUR/xbrli:shares`) :
  l'unité dépend du fait, pas de l'entreprise.
- TotalEnergies publie deux CA : `ifrs-full:RevenueFromContractsWithCustomers` (214 550 M$ en 2024) et
  `tot:RevenueFromContractsWithCustomersExcludingExciseTax` (195 610 M$, hors droits d'accises).
  À documenter dans la table de correspondance des concepts et à tester dans le jeu d'évaluation.
- Un rapport contient aussi des soldes d'ouverture (instants de N-3) pour la variation des capitaux propres.

**Blocs / Docling (Python)**
- Les titres de section ne sont pas reconnus par Docling (tous au niveau 1) : niveau lu dans la numérotation,
  regex vérifiée sur les 9 DEU. Format « n + espace » (« 8 Comptes consolidés ») rejeté car indiscernable
  des chiffres mis en avant (« 48 Mt CO2 éq. »).
- `df[...]`, `re.sub`, `split`, `join` renvoient un nouvel objet : une opération dont on ne récupère pas
  le résultat ne fait rien (bug de la première version de `nettoyer()`).
- Performance : ne pas refaire dans une boucle un travail qui ne change pas (sérialiseur Markdown de Docling
  reconstruit à chaque tableau → 1 minute ; construit une seule fois → quelques secondes).
- Un `set` pour tester l'appartenance (`texte in bandeaux`) : instantané, contrairement à une liste.
- Ajouter des entreprises : règles générales, rapport de qualité, un test par nouveau cas avant de corriger
  (non-régression), particularités isolées dans une configuration, et l'évaluation décide de ce qui compte.

### Choix
- Deux niveaux : une table `faits_bruts` qui garde toutes les versions de chaque fait (10 colonnes, sans les
  faits textuels), pour pouvoir expliquer et auditer les valeurs qui changent d'un rapport à l'autre.
- Un fait est identifié par (entreprise, concept, periode, axes).
- Une vue `faits` qui garde, pour chaque fait, la version du rapport le plus récent (plus grande `annee_rapport`).
- Colonnes : entreprise, concept, exercice, type_periode, axes, montant, unite, decimals, periode, annee_rapport.
  `periode` (brute) est gardée à côté d'`exercice` (calculé) pour pouvoir vérifier le calcul.
  `valeur` (texte) et `id` sont écartés (`id` n'est pas stable d'une source à l'autre).
- Faits textuels non chargés : ce sont des notes annexes en HTML, déjà présentes dans le texte des DEU.
- La base est reconstruite de zéro à chaque lancement.

- Blocs : un bloc par paragraphe, élément de liste, note de bas de page ou tableau ; les titres numérotés
  mettent à jour la section et ne deviennent pas des blocs ; les titres non numérotés restent des blocs (contexte).
- Écartés : images, sommaires, bandeaux de page (couche furniture et fuites identiques à un bandeau connu),
  textes sans lettre ni chiffre, textes répétés plus de 50 fois dans un DEU (artefacts).
- Reportés : périmètre consolidé/social (semaine 5 : les bandeaux ne l'indiquent pas chez LVMH et TotalEnergies),
  numéro de page imprimé (semaine 6, citations). La page stockée est l'index du fichier PDF.

### Problèmes rencontrés
- Bugs dans `aplatir()` : `fait["valeur"]` au lieu de `fait["value"]`, puis variable de boucle utilisée après
  la boucle (tous les montants à NaN), puis `df["value"]` au lieu de `df["valeur"]`.
- `charger()` ignorait son paramètre `chemin` (chemin d'Engie 2024 écrit en dur), et `construire_base()` son
  paramètre `chemin_db` : vérifier que chaque paramètre est utilisé.
- `table` est un mot réservé du SQL : ne pas l'utiliser comme nom de variable dans une requête.
- Chaînes Python collées sans séparateur dans la requête SQL : utiliser des triples guillemets.
- Requête vide avec `axes = NULL` (au lieu de `IS NULL`).
- « Existing object faits is of type Table » : passage de TABLE à VIEW sur une base existante, puis base restée
  en mémoire à cause d'une connexion non fermée → redémarrage du noyau.
- Audit : 7 faits dont la valeur change d'un rapport à l'autre, tous des totaux :
  - un vrai retraitement : BPA dilué 2023 d'Engie (0,87 € puis 0,88 €) ;
  - six changements de signe chez LVMH (minoritaires 2022-2023 dans le résultat net et le résultat global,
    impôt payé 2023-2024). Pour l'impôt payé, le rapport 2023 donne +5 933 pour 2022 mais −6 106 pour 2023 :
    erreur de balisage, corrigée dans le rapport 2025. La règle « le plus récent gagne » garde la version corrigée.
  - Les données XBRL officielles contiennent des erreurs de balisage.

- `export_to_markdown(doc=doc)` de Docling reconstruit un sérialiseur pour chaque tableau : extraction très lente.
- Engie 2025 : 12 922 blocs « CH1 » (marqueur caché dans le PDF) → 21 456 blocs au lieu de ~8 500.
  Repéré grâce au rapport de qualité, corrigé par une règle générale (texte répété > 50 fois).
- Un titre « NOTE n » (niveau 1) efface le chapitre au-dessus (6.2 Comptes consolidés) : la section commence
  à la note. Sans gravité dans un même périmètre ; à revoir avec le périmètre en semaine 5.
- Sauvegardes de VS Code qui écrasaient des modifications faites en parallèle : recharger avant d'enregistrer.

### Questions
- Faut-il ajouter `Path(chemin_db).unlink(missing_ok=True)` et un bloc `with` dans `construire_base()` ?
- Quel CA retenir pour TotalEnergies dans la table de correspondance (avec ou hors droits d'accises) ?

### Prochaine semaine
- Semaine 3 (baseline RAG) : chunking naïf des blocs, embeddings bge-m3 + Qdrant, recherche top-k vectorielle,
  prompt de génération + appel LLM, script question → réponse + sources.

## Semaine 4 (du 2 au 8 nov. 2026) — semaine 3 du planning : baseline RAG

### Ce que j'ai fait
- Étape 0 (concepts) : embedding, similarité cosinus, chunking, base vectorielle, appliqués au projet.
- Étape 1 (chunking naïf) : module `src/ragf/chunks.py`.
  - `fenetres(n_mots, taille, recouvrement)` : intervalles [debut, fin) des chunks.
  - `aplatir_mots(blocs)` : tous les mots bout à bout + `origines` (indice du bloc de chaque mot).
  - `construire_chunks(blocs, taille, recouvrement)` : texte + métadonnées de chaque chunk.
  - `construire_tous_chunks(dossier_blocs, dossier_chunks, taille, recouvrement)` : un fichier par DEU.
- Nouveau module `src/ragf/jsonl.py` : `ecrire_jsonl()` (déplacée depuis `blocs.py`) et `lire_jsonl()`.
- `python -m ragf.ingest` a une étape 3/3 (chunks + rapport de qualité), options `--taille`, `--recouvrement`, `--chunks`.
- Résultat : 11 144 chunks dans `data/interim/chunks/naif_350_35/` (30 Mo), de 739 (LVMH 2023) à 1 805
  (TotalEnergies 2025) par DEU, 1,4 à 1,6 page par chunk en moyenne.
- Tests : `tests/test_chunks.py` (fenêtres, aplatissement, chunks, écriture) et `tests/test_jsonl.py`.

Format d'un chunk :
```json
{"id": "engie_2024_c00012", "entreprise": "engie", "annee_rapport": 2024, "texte": "...",
 "page_debut": 396, "page_fin": 397, "sections": ["NOTE 14 ...", "NOTE 14 ... > 14.2 ..."],
 "ids_blocs": ["engie_2024_00152", "engie_2024_00153"]}
```

### Ce que j'ai appris

**Concepts RAG**
- Un embedding transforme un texte en vecteur de taille fixe (1 024 pour bge-m3) : deux textes de même sens
  donnent des vecteurs proches, même sans mot commun. Le modèle est entraîné par apprentissage contrastif
  sur des paires (question, passage), d'où l'asymétrie question courte / passage long qui fonctionne.
- Un embedding capture le sens, pas les valeurs exactes : « CA 2023 » et « CA 2024 », ou deux montants,
  donnent des vecteurs très proches. D'où BM25 (semaine 5) et le routeur DuckDB (semaine 6).
- Similarité cosinus = angle entre les vecteurs (la norme est ignorée). Avec des vecteurs normalisés,
  cosinus = produit scalaire.
- La question et les chunks doivent être encodés par le même modèle : chaque modèle a son propre espace.
  Changer de modèle = ré-encoder tout le corpus.
- Pourquoi découper : limite de taille du modèle (8 192 tokens pour bge-m3, la raison la moins importante),
  dilution (un seul vecteur pour plusieurs sujets n'est proche d'aucune question), coût du prompt et
  précision des citations. Compromis : trop petit = perte de contexte, trop grand = dilution.
- Recouvrement : une phrase coupée à la frontière reste entière dans l'un des deux chunks.
- À 40 000 vecteurs, une recherche exacte en numpy suffit (quelques ms). Qdrant apporte les métadonnées
  stockées avec le vecteur, les filtres pendant la recherche, la persistance et l'index HNSW (recherche
  approchée rapide sur des millions de vecteurs).

**Python**
- `for _ in len(liste)` plante (`'int' object is not iterable`) : il faut `range(len(liste))`, ou mieux
  `origines.extend([i] * len(mots_du_bloc))`.
- `append(x)` ajoute un seul élément ; `extend(x)` ajoute chaque élément de x. `extend` sur un dictionnaire
  ajoute ses clés.
- `list(dict.fromkeys(valeurs))` : dédoublonne en gardant l'ordre (clés uniques, ordre d'insertion conservé).
- `str.split()` sans argument coupe sur tous les espaces et ne renvoie jamais de chaîne vide.
- Une boucle `while` doit avoir une quantité qui progresse vers la condition d'arrêt (variant de boucle) :
  ici `pas = taille - recouvrement > 0`, vérifié en tête de fonction (`ValueError` sinon).
- Une boucle sans corps est une erreur de syntaxe : tout le module ne s'importe plus (mettre `pass`).
- Tests par propriétés : vérifier des règles toujours vraies (premier chunk à 0, dernier à n_mots, recouvrement
  exact entre voisins) en plus des cas précis.

### Choix
- Unité : les mots (`split()`), pas les tokens ni les caractères : on ne coupe jamais un mot, et le bloc
  d'origine de chaque mot est facile à suivre. 350 mots ≈ 590 tokens : ratio mesuré à 1,67-1,69 token/mot
  (notebook 06, 200 chunks d'Engie, LVMH et TotalEnergies 2024), chunk le plus long 885 tokens.
- Taille 350 mots, recouvrement 35 (10 %) : valeurs courantes pour une baseline, à comparer en semaine 5.
- Dernier chunk plus court que la taille : gardé tel quel (simplicité).
- `sections` = liste ordonnée sans doublons : ne perd aucune information, filtrable dans Qdrant ; on peut en
  déduire une section principale plus tard, l'inverse est impossible.
- Texte recollé avec des espaces : les retours à la ligne des tableaux Markdown sont perdus (accepté pour
  une version naïve, corrigé par le chunking structuré).
- Un dossier par configuration (`naif_350_35/`) : plusieurs découpages coexistent pour le tableau d'ablation,
  et le nom du dossier dit quelle configuration a produit les fichiers.
- `jsonl.py` séparé de `blocs.py` : lire des chunks ne doit pas charger Docling.
- Où noter les choses : les valeurs dans le code et dans le tableau d'ablation (`eval/ablation.csv`),
  les raisons ici.

Configuration de la baseline (ligne « Baseline » du tableau d'ablation) :

| Paramètre | Valeur |
|---|---|
| Chunking | naïf, taille fixe |
| Taille / recouvrement | 350 / 35 mots (≈ 590 / 60 tokens) |
| Embedding | bge-m3, 1 024 dim., normalisés |
| k | 5 |
| LLM | openai/gpt-oss-120b via Groq (offre gratuite), température 0 |

### Problèmes rencontrés
- `fenetres` : `append([x, taille])` (fin fixe, listes au lieu de tuples), condition `x <= n_mots`
  (fenêtres en trop et une fenêtre pour un texte vide), boucle infinie si `recouvrement >= taille`.
- `aplatir_mots` : `for _ in len(...)`. Le test sur une liste vide passait quand même : la ligne fautive
  n'était jamais exécutée. Il faut tester plusieurs cas.
- Le plan prévoyait 30 000 à 40 000 chunks : il y en a 11 144 (environ 3,5 millions de mots).
- 40 à 50 % des chunks chevauchent plusieurs sections chez Engie et LVMH, 24-25 % chez TotalEnergies :
  c'est le défaut du chunking naïf que le chunking structuré doit corriger (à mesurer en semaine 5).

### Questions
- Ratio tokens/mot mesuré (notebook 06) : 1,68 en moyenne, stable entre les trois entreprises. Plus que
  les 1,3-1,5 attendus pour du français courant : chiffres, `|` des tableaux et sigles coûtent beaucoup
  de tokens. Sans conséquence : max 885 tokens, très loin de la limite de 8 192 de bge-m3.
- Hypothèses à vérifier en semaine 4 : la baseline se trompera souvent d'année (comparatifs N-1 dans chaque
  rapport, pas de filtre) et sera faible sur les questions chiffrées.

### Étape 2 : embeddings (15 nov. 2026)
- Module `src/ragf/embeddings.py` : `encoder_chunks()` (écrite par moi), `construire_embeddings()`,
  `charger_embeddings()`, commande `python -m ragf.embeddings`. Tests : `tests/test_embeddings.py` (faux modèle).
- Résultat : 11 144 vecteurs de 1 024 dimensions (float32, normalisés), 44 Mo, dans
  `data/processed/embeddings/naif_350_35__bge-m3/` (`<deu>.npy` + `<deu>.ids.json`). Vérifié : identifiants
  alignés avec les fichiers de chunks, normes = 1, aucun NaN.
- Durée : 55,6 min sur le MacBook Air (GPU `mps`, batch de 16, 701 batches), de 3,9 à 5 s par batch :
  ralentissement par la chauffe (pas de ventilateur). Estimation initiale (15-20 min) trop optimiste.
- Choix : un dossier par couple (configuration de chunks, modèle) ; un fichier par DEU pour pouvoir reprendre
  après une interruption ; ids écrits avant le `.npy` (sa présence = DEU terminé) ; `charger_embeddings()`
  lève une erreur si ids et vecteurs n'ont pas la même longueur (contre le bug silencieux du désalignement).
- Appris : le modèle est passé en paramètre (chargé une seule fois, et remplaçable par un faux modèle dans
  les tests = injection de dépendance) ; `1.0000001` = arrondi float32, tester avec `np.allclose` ;
  une erreur `list indices must be integers ... not str` = une liste indexée par une clé (`chunks["texte"]`
  au lieu de `chunk["texte"]`) ; pluriel pour la liste, singulier pour l'élément.
- `caffeinate -i -w <pid>` empêche la veille du Mac pendant un long calcul.

### Étape 3 : indexation Qdrant (16 nov. 2026)
- Module `src/ragf/index.py` : `construire_points()` (écrite par moi), `creer_collection()`, `indexer()`,
  commande `python -m ragf.index`. Tests : `tests/test_index.py` (Qdrant `":memory:"`). 62 tests au total.
- Résultat : collection `naif_350_35__bge-m3` dans `data/processed/qdrant/` (mode local), 11 144 points,
  indexés en 11 s. Point = id entier global + vecteur + payload (le chunk complet).
- Choix : Qdrant n'accepte qu'un entier ou un UUID comme id → compteur global 0..N-1, l'id lisible est dans le
  payload ; collection recréée à chaque indexation ; nom de collection = dossier d'embeddings ; vérification
  que les ids des embeddings correspondent aux chunks avant d'indexer ; envoi par paquets de 256.
- Appris : upsert = remplacement si l'id existe (une numérotation par DEU écraserait les DEU précédents) ;
  `zip(..., strict=True)` lève une erreur si les longueurs diffèrent (sinon `zip` tronque en silence) ;
  `enumerate(..., start=n)` ; ne pas nommer une variable `id` (fonction intégrée) ; une fonction sans
  `return` renvoie `None` ; Qdrant local = un dossier verrouillé par un seul client à la fois (fermer le client).

### Étape 4 : recherche top-k (16 nov. 2026)
- `src/ragf/recherche.py` : `rechercher(question, modele, client, collection, k)` (écrite par moi) : encode la question
  (même modèle, normalisée, sans préfixe pour bge-m3), interroge Qdrant, renvoie les payloads + score.
- Vérification sur 5 questions (détail dans le notebook 07) :
  - CA de TotalEnergies 2024 : bonne entreprise et bonne année, mais aucun des 5 chunks ne contient la réponse.
    Le montant est dans 8 chunks, sous « Produits des ventes », dans des tableaux. Exemple type pour expliquer
    en entretien pourquoi une recherche hybride (BM25) et un routeur vers DuckDB.
  - Facteurs de risque LVMH : partiellement pertinent, années mélangées. Dette nette Engie/TotalEnergies : les deux
    entreprises remontent, mais pas la dette nette. Marge LVMH : hors sujet.
  - Piège Danone : 5 résultats quand même, scores 0,51-0,54 contre 0,65-0,75 pour les autres questions.
    La recherche ne s'abstient jamais : c'est à la génération de dire « je ne sais pas ».
- Appris : toujours ranger le résultat d'un appel dans une variable (`vecteur = modele.encode(...)[0]`),
  sinon il est perdu ; `{**d, "score": s}` copie un dictionnaire en ajoutant une clé ; `encode` prend une liste
  et renvoie une matrice (`[0]` pour une seule question).

### Décision : LLM de génération (16-17 nov. 2026)
- Contrainte : projet personnel pour le CV, **zéro coût**. L'API de Claude (payante à l'usage) est écartée.
- Premier choix, Mistral (offre gratuite « Experiment »), **abandonné le 17 nov.** : sur un compte neuf, la console
  affiche « Votre organisation est sur le plan Free. Passez à un plan supérieur pour activer vos clés API ».
  Mistral a supprimé l'accès gratuit à l'API à l'automne 2026 ; les guides en ligne (et ma première recherche)
  décrivaient l'ancienne offre. Leçon : vérifier la date des sources sur tout ce qui touche aux prix et aux quotas.
- Options gratuites restantes (sans carte bancaire) :
  - **Groq (retenu)** : offre gratuite permanente, limitée seulement par des quotas (requêtes et tokens par minute
    et par jour, variables selon le modèle) ; ne s'entraîne pas sur les données ; API compatible OpenAI ; très rapide.
    Modèles open source (Llama, Qwen, GPT-OSS).
  - Google Gemini (AI Studio) : offre gratuite pour les modèles Flash, mais quotas réduits plusieurs fois depuis
    fin 2025 et données utilisées pour l'entraînement. Gardé en secours.
  - Ollama en local : gratuit et hors ligne, mais petits modèles seulement sur le MacBook Air.
- Choix d'architecture : appeler le LLM via le format OpenAI (base_url + modèle + clé dans `.env`). Changer de
  fournisseur = changer 3 lignes de `.env`, pas le code. Protège le projet contre les changements d'offres gratuites.
- Clé d'API dans `.env` (ignoré par git), jamais dans le code.
- Quotas de l'offre gratuite Groq pour `openai/gpt-oss-120b` (relevés le 18 nov. 2026, console > Limits) :
  30 requêtes/min, 1 000 requêtes/jour, **8 000 tokens/min**, **200 000 tokens/jour**. Une question ≈ 5 000 à 6 000 tokens
  (≈ 4 000 de prompt + raisonnement + réponse) → ~1 question par minute, et ~35 questions par jour au maximum.
  Conséquence pour l'évaluation (semaine 4) : 60 questions ne tiennent pas en une journée avec ce modèle, encore moins
  avec un LLM-juge. Pistes : limiter le raisonnement, réduire la taille du prompt, étaler sur deux jours.
  `gpt-oss-20b` a exactement les mêmes quotas (30 / 1K / 8K / 200K) : il ne règle pas le problème à lui seul.

### Étape 5 : génération (17 nov. 2026)
- `src/ragf/generation.py` : `formater_passages()` et `construire_messages()` (écrites par moi), `PROMPT_SYSTEME`
  (5 règles : passages uniquement, citation [n] après chaque affirmation, phrase d'abstention fixe, chiffres avec unité
  et année, français concis), `creer_client()` et `generer()` (client OpenAI vers Groq, température 0).
- Clé Groq dans `~/.config/ragf/.env`, hors du dépôt et hors des dossiers partagés avec l'assistant.
- Notebook 08 : réponse LVMH détaillée et citée (une erreur de classement d'un risque, années mélangées sans être dites) ;
  abstention correcte sur TotalEnergies (réponse absente des passages, alors que le modèle la connaît sûrement) et sur Danone.
  Latence : recherche < 1 s, génération 1 à 18 s.
- Appris : messages `system` (règles) / `user` (passages puis question, la question en dernier) ; numéroter les passages
  pour des citations courtes, vérifiables et exploitables par le script ; température 0 pour la reproductibilité ;
  modèle de raisonnement (tokens de réflexion comptés dans les quotas) ; dans une f-string, `{1}` est évalué (donne 1) ;
  une variable calculée mais jamais utilisée (`n`) signale souvent un oubli.

### Étape 6 : commande `python -m ragf.ask` (18 nov. 2026)
- `src/ragf/ask.py` : question en argument (+ options `-k`, `--tous`, `--modele-llm`…), chargement du modèle
  d'embedding, de Qdrant et du client LLM, recherche, génération, puis affichage des **seules sources citées**
  (et des citations vers des passages inexistants, signe d'une citation inventée). `numeros_cites()` dans
  `generation.py` (expression régulière `\[(\d+)\]`), réutilisable pour la précision des citations en semaine 4.
- Tests : `tests/test_generation.py`, `tests/test_ask.py`. **75 tests** au total.
- Essais : réponse LVMH citée (mêmes erreurs de classement, présentée cette fois sous forme de tableau Markdown) ;
  abstention sur Danone en 1,3 s (les 18-26 s d'hier venaient bien du quota de tokens par minute).
- Temps : chargement 10-12 s (modèle bge-m3 rechargé à chaque commande), recherche < 1,5 s, génération 1-3 s.
  → en semaine 8, une API qui charge le modèle une seule fois au démarrage.
- Appris : `re.findall` renvoie des chaînes ; `[n]` du LLM = `passages[n - 1]` ; sans vérification, `[0]` donnerait
  `passages[-1]` (le dernier passage) sans erreur : encore un bug silencieux.

## Bilan de la semaine 3 du planning : baseline RAG (2 au 18 nov. 2026)

**Livrable** : une baseline de bout en bout, montrable en ligne de commande.
```
question ─► bge-m3 ─► Qdrant (top-5 cosinus) ─► prompt numéroté ─► gpt-oss-120b (Groq) ─► réponse + sources citées
```

**Configuration** (ligne « baseline » de `eval/ablation.csv`, scores à mesurer en semaine 4) : chunking naïf
350 / 35 mots (≈ 590 / 60 tokens), bge-m3 normalisé, recherche vectorielle seule, k = 5, `openai/gpt-oss-120b`
via Groq (offre gratuite), température 0.

**Ce que la baseline fait bien** : elle n'invente pas (abstention correcte quand les passages ne contiennent pas
la réponse) et chaque affirmation est citée et vérifiable.

**Ses défauts, et l'amélioration prévue pour chacun** (à mesurer une par une) :

| Défaut observé | Exemple | Amélioration prévue |
|---|---|---|
| bon document, mauvais passage | CA de TotalEnergies : « Produits des ventes », dans un tableau, absent du top 5 | BM25 (sem. 5), routeur DuckDB (sem. 6) |
| années mélangées | facteurs de risque LVMH : passages 2023, 2024 et 2025 | filtres de métadonnées (sem. 5) |
| chunks à cheval sur deux sections (25 à 50 %) | passage « Le Bon Marché » qui contient le tableau des risques | chunking structuré (sem. 5) |
| classement peu précis (scores serrés, 0,01 à 0,05 d'écart) | toutes les questions | reranker (sem. 5) |
| erreurs de fidélité dans la génération | risques mal classés, niveaux de criticité inventés | mesure par LLM-juge (sem. 4), puis prompt |

**Contraintes découvertes**
- Mistral n'a plus d'offre d'API gratuite → Groq. Quotas : 8 000 tokens/min et 200 000 tokens/jour (≈ 35 questions
  par jour) : l'évaluation de la semaine 4 devra en tenir compte.
- La réponse du LLM change avec la seule mise en forme du prompt : ne jamais juger un prompt sur un exemple.

**Bilan personnel** : écrit moi-même `fenetres` (version de départ), `aplatir_mots`, `encoder_chunks`,
`construire_points`, `rechercher`, `formater_passages`, `construire_messages` ; la plomberie (écriture sur disque,
commandes, tests) a été écrite avec l'assistant puis relue. Points à retravailler : ranger le résultat de chaque
appel dans une variable, pluriel / singulier (`chunks` / `chunk`), relire qu'une variable calculée est bien utilisée.

### Prochaine étape
- Semaine 4 : jeu d'évaluation v1 (questions des 4 types, réponses attendues, métriques), puis premier score de la
  baseline dans `eval/ablation.csv`. Décider comment tenir dans les quotas Groq.

## Semaine 4 du planning : jeu d'évaluation v1 (26 nov. → 13 déc. 2026)

### Étape 0 : concepts (26 nov.)
- Deux familles de métriques. **Recherche** (sans LLM, gratuites) : Recall@k, MRR. **Génération** (avec LLM) :
  abstention, exactitude numérique, précision des citations, fidélité (LLM-juge).
- Pertinence d'un chunk décidée par **pages** (entreprise, année du rapport, page), jamais par `chunk_id` :
  les identifiants changeront avec le chunking de la semaine 5.
- **Exactitude ≠ fidélité** : fidèle mais fausse = mauvais passage retrouvé (problème de recherche) ;
  exacte mais infidèle = le LLM répond de mémoire (problème de génération). Mesurer les deux dit quelle brique réparer.
- **30 % des questions mises de côté** (lot `test`) : choisir des réglages en regardant les scores revient à
  « entraîner » le système sur ces questions ; seul un lot jamais regardé mesure la vraie performance.
  Avec ~40 questions, une question vaut 2-3 points : un écart de 2-3 points est du bruit.
- Quota Groq : une passe de génération sur ~42 questions ≈ 230 000 tokens > quota du jour (200 000) →
  enregistrer les réponses sur disque, pouvoir reprendre une évaluation interrompue, juge sur peu de tokens.

### Étapes 1-2 : jeu d'évaluation (1er déc.)
- `eval/questions.jsonl` : **60 questions** (24 chiffres, 12 comparaisons, 12 qualitatives, 12 pièges),
  lot `test` = 18 questions tirées au hasard (stratifié par type, graine 20261201), pilote q001-q010 en `dev`.
- `eval/README.md` : format, conventions, règle de pertinence, métriques, lots.
- Format en **preuves** : une preuve par information nécessaire, chacune avec des **sources alternatives**
  (un chiffre de l'exercice N est aussi dans le DEU N+1). Sans ça, une comparaison et un comparatif se confondent.
- **`pages` = position dans le fichier PDF**, pas le numéro imprimé (Engie, LVMH : +2 ; TotalEnergies : +0).
  Même convention que Docling, donc que `page_debut` / `page_fin`.
- Règle de pertinence : une page compte si elle suffit pour répondre (bon chiffre, bonne année, libellé clair).
  Exclus : tableaux de variation des capitaux propres, sous-périmètres de même valeur, coïncidences.
  Règle fixée avant tout score.
- Questions et pages préparées par l'assistant (valeurs ESEF + recherche dans les PDF, 405 couples page/valeur
  vérifiés), relues par moi : pilote vérifié page par page, qualitatives q041-q050 relues (pages ajoutées pour
  q043, q049 ; q046 découpée en deux preuves).
- Découvertes dans les données :
  - TotalEnergies : « chiffre d'affaires » = 214 550 M$ (avec droits d'accises) dans les comptes, mais
    « chiffre d'affaires net » = produits des ventes = 195 610 M$ dans les tableaux de durabilité → toujours
    écrire « produits des ventes » (constat de la semaine 3 à corriger).
  - DEU TotalEnergies 2025 p52 : résultat net 2025 = 13 217 (faute de frappe), 13 127 partout ailleurs (q014).
  - Docling, Engie 2025 : ligature « fi » mal extraite (« ˱nanciers », « ef˱cacité ») → BM25 pénalisé.
  - Fil des `sections` faux dans beaucoup de chunks (anciens titres empilés) → à corriger avant de s'en servir.
  - Engie 2023 p68 : « 52 Mt » pour le scope 3, autre grandeur que les 52 Mt de la production d'énergie.

### Étape 3 : métriques de recherche et `run_eval` (1er déc.)
- `src/ragf/evaluation.py` (fonctions pures) : `chunk_couvre_preuve`, `recall`, `rang_reciproque`, `moyenne`.
  `tests/test_evaluation.py` : 17 tests. **92 tests** au total.
- `src/ragf/run_eval.py` : `python -m ragf.run_eval` (lot dev), une seule recherche à k = 20 par question
  (les 5 premiers = recherche à k = 5), résultats par question dans `eval/resultats/`, ligne de la configuration
  dans `eval/ablation.csv` (colonne `recall_at_20` ajoutée). 42 questions en 2,7 s, aucun appel à Groq.
- **Premier score de la baseline** (33 questions avec preuves) :

| groupe | n | R@5 | R@20 | MRR |
|---|---|---|---|---|
| tous | 33 | 0,258 | 0,611 | 0,260 |
| chiffre | 17 | 0,176 | 0,529 | 0,164 |
| comparaison | 8 | 0,375 | 0,646 | 0,379 |
| qualitatif | 8 | 0,312 | 0,750 | 0,348 |

- Analyse des 165 chunks du top 5 : 75 % du bon DEU, 25 % de la bonne entreprise mais d'une autre année,
  **0 % d'une autre entreprise**. 24 des 26 questions ratées ont le bon DEU dans leur top 5, mais pas la bonne page.
  → le problème principal est de trouver le bon passage dans le bon document ; le filtre par année ne suffira pas.
- R@20 (0,61) ≫ R@5 (0,26) : plus d'un tiers des preuves sont trouvées mais classées entre 6 et 20.
- Choix pour la semaine 5 : **recherche hybride d'abord** (BM25 peut faire entrer de nouvelles pages dans le top 20 :
  R@5 et R@20 peuvent monter), **puis reranker** (ne change que l'ordre : R@20 inchangé, R@5 plafonné au R@20).
- Appris (bugs silencieux trouvés en revue ou par les tests) : itérer sur un dict parcourt ses clés
  (`preuve` au lieu de `preuve["sources"]`) ; `pass` ne saute rien, c'est `continue` ; `continue` vs `break`
  (compter une preuve deux fois) ; `<` exclut les bornes ; `len(preuve)` vs `len(preuves)` ; `+= 0` ;
  `is` seulement pour `None`, `==` pour les valeurs ; tester `nombre == 0` et non `somme == 0` ;
  un `assert` vide casse tout le fichier de tests ; deux tests de même nom : le second écrase le premier.
  Un bug dans une métrique ne plante pas : il donne un score plausible et faux → tests indispensables.
- Bilan personnel : écrit moi-même `chunk_couvre_preuve`, `recall`, `rang_reciproque`, `moyenne` (corrigée par
  l'assistant pour le cas « que des zéros ») et leurs tests ; `evaluer_question` et la plomberie de `run_eval`
  écrites par l'assistant puis expliquées.

### Audit des annotations (4 déc.)
- Lecture des 12 réponses `reponse_sans_preuves` : 6 erreurs de « grandeur voisine » (q003, q028 : branche Mode
  et Maroquinerie au lieu du groupe ; q014 : résultat net ajusté ; q019, q021 : guidance au lieu du réalisé ;
  q020 : comptes sociaux d'ENGIE SA au lieu des comptes consolidés), 2 réponses partielles honnêtes (q044, q046)
  et 4 réponses justes venues de pages non annotées.
- Pages ajoutées selon la règle de pertinence (page suffisante pour répondre), lot dev uniquement :
  q023 (LVMH 2024 p360-361, 2025 p366-367 : note sur les stocks, oubliées car « stocks » n'était pas sur la ligne
  du chiffre), q007 (TotalEnergies 2025 p176, 181, 304), q050 (p304), q042 (18 pages citant les 5 secteurs).
- Biais connu : un audit guidé par les réponses n'ajoute que les pages trouvées par le système → hausse asymétrique.
  Garde-fous : décision par la règle, lot test non touché, scores avant / après notés ci-dessous.
- Scores de recherche (lot dev, 33 questions) avant → après l'audit :
  R@5 0,258 → **0,348**, R@20 0,611 → **0,641**, MRR 0,260 → **0,325** ;
  qualitatif R@5 0,312 → 0,562 ; chiffre 0,176 → 0,235 ; comparaison inchangé (0,375).
  Abstention : bonne décision 71 % → 79 %, réponse sans les preuves 46 % → 39 %.
- **Audit systématique des chiffres** (indépendant des réponses du système, donc lots dev ET test) : pour chaque
  valeur non dérivée, toutes les pages des DEU de l'entreprise qui contiennent le chiffre sans être annotées
  (107 candidates), tranchées avec la règle. Ajoutées : q012 (p54), q017 et q031 (« Chiffres d'affaires » au pluriel,
  notes par zone géographique, tableaux de taxonomie), q018 (p316, p395), q026 (graphiques de production p8-9),
  q028 (p391), q029 (p7, nouvelle source DEU 2025 p636), q032 (tableaux de ventes trimestrielles et par zone).
  Écartées : tableaux de variation des capitaux propres, coïncidences (nombre d'actions = 2 434, couverture de
  change = 1 570, exposition nette = 3 827…), sous-périmètres, graphiques sans année lisible (LVMH p4, dividendes
  TotalEnergies), chiffre ambigu (Engie 2024 p119), trésorerie d'ouverture (Engie 2025 p360).
- **Seconde passe, plus de contexte** (10 lignes autour du chiffre + titre de section, image de la page si besoin) :
  tous les ajouts confirmés ; 3 exclusions corrigées en ajouts : Engie 2024 p119 (colonnes 2017 / 2024 : non ambigu),
  LVMH 2025 p4 (graphique des boutiques avec ses années), LVMH 2025 p322 (« Évolution du résultat opérationnel
  courant ») ; graphique des dividendes TotalEnergies vérifié sur l'image : années présentes sous les barres,
  mais perdues par pdftotext → ajouté (DEU 2023 p396, 2024 p426, 2025 p426). Restent exclus : variation des capitaux
  propres, coïncidences, sous-périmètres, Engie 2023 p222 (« Comptes bancaires », libellé non équivalent).
  Leçon : juger un graphique sur le texte extrait est risqué (étiquettes d'axes perdues).
- **Scores de référence de la baseline après les deux audits** (lot dev, 33 questions) : R@5 **0,379**,
  R@20 **0,641**, MRR **0,330** (chiffre 0,294 / 0,529 / 0,222 ; comparaison 0,375 / 0,646 / 0,379 ;
  qualitatif 0,562 / 0,875 / 0,510). Abstention : bonne décision 81 %, réponse sans les preuves 36 %.
  Annotations figées à partir d'ici : toute nouvelle configuration se compare à ces chiffres.
- Leçon : 4 annotations incomplètes faisaient perdre 9 points de R@5. Sur un petit jeu, la qualité des annotations
  pèse autant que le système. Toute comparaison de configurations doit utiliser exactement les mêmes annotations
  (relancer la baseline après chaque correction).

### Étape 4 : métriques de génération (2 → 13 déc.)
- **Génération reprenable** (`python -m ragf.generer_reponses`) : réponses du LLM écrites ligne par ligne dans
  `eval/reponses/baseline_dev.jsonl` avec les passages envoyés ; le fichier sert de mémoire (`ids_deja_faits`),
  un arrêt (quota, Ctrl+C) ne perd que la question en cours ; pause de 50 s pour rester sous 8 000 tokens/min.
  42 réponses en ~35 min, sans erreur de quota (les abstentions coûtent peu de tokens).
- **Abstention** (`est_abstention`, `classer_reponse`) : comparaison au message après normalisation (guillemets,
  gras, point final), jamais par simple inclusion (« je ne trouve pas… Toutefois [2] indique… » n'est pas une
  abstention). Six catégories en croisant type de question × preuves dans les passages × abstention.
  Une réponse qui **corrige une prémisse fausse** compte comme une réussite.
- **Exactitude numérique** (`extraire_nombres`, `valeur_retrouvee`, `exactitude`) : expression régulière pour les
  nombres français (espace fine insécable `\u202f`, virgule décimale, gras), échelle (« milliards », « G$ » ×1 000
  si l'attendu est en millions ; « GW » est une unité, pas une échelle), tolérance relative 0,5 %, valeurs
  dérivées (écarts, %) exclues : elles testent l'arithmétique du LLM. **Devise ajoutée le 13 déc.** : q011
  (« 27 263 millions d'euros » pour des dollars) était comptée juste → exactitude 0,24 → 0,20.
- **Précision des citations** : `numeros_cites` reconnaît aussi `【n】` et `【n†L1-L4】` (17 citations sur 38 en
  crochets pleine largeur : sans correction, la moitié des citations auraient été invisibles) ; une citation
  hors limites compte comme non pertinente (dénominateur = tous les numéros cités).
- **Fidélité (LLM-juge, `python -m ragf.juge`)** : le juge ne voit que les passages cités (on mesure
  l'attribution) ; prompt strict (même périmètre, même nature, même période ; identifier DE QUOI PARLE le passage
  avant de juger un chiffre) ; raisonnement puis ligne `VERDICT:` ; `lire_verdict` tolérant au format.
  - Calibration sur 4 cas (q003, q007, q019, q028) : `gpt-oss-20b` (prévu, quota séparé) valide des chiffres de
    la branche Mode et Maroquinerie attribués à LVMH → écarté ; `gpt-oss-120b` : 4/4 une fois corrigé un bug de
    lecture du verdict (`**Verdict** : INFIDELE`). Mon attendu pour q019 était faux : la réponse dit « prévu »,
    elle est **fidèle aux passages mais fausse** (l'exactitude l'a déjà comptée).
  - Validation sur 10 autres cas tirés au hasard (`eval/validation_juge.md`) : **accord 8/10** ; les deux
    désaccords (q011 unité, q021 indicateur assimilé à un autre) vont dans le sens indulgent → le score est un
    **plafond**. Juge = même modèle que le générateur : indulgence attendue (sur q011, il a inventé « euros »).
  - Même à température 0, un verdict peut changer d'un appel à l'autre (q007 : fidele puis partiel).
- Pour la semaine 5 : le titre de section n'est pas dans le chunk (le tableau des ventes de Mode et Maroquinerie
  ne dit pas « Mode et Maroquinerie ») → **contextual chunk headers** à tester ; question difficile à ajouter dans
  une v2 du jeu : frontière euros / dollars (idée du 13 déc.).

## Bilan de la semaine 4 du planning : jeu d'évaluation v1 (26 nov. → 13 déc. 2026)

**Livrables** : `eval/questions.jsonl` (60 questions annotées, 18 en test), `eval/README.md`, `run_eval`,
`generer_reponses`, `noter_reponses`, `juge`, `eval/validation_juge.md`, ligne `baseline` complète. **132 tests**.

**Baseline mesurée** (lot dev, 42 questions dont 33 avec preuves) :

| R@5 | R@20 | MRR | Exactitude | Fidélité | Précision citations | Bonne décision d'abstention | Latence |
|---|---|---|---|---|---|---|---|
| 0,379 | 0,641 | 0,330 | 0,20 | 0,87 (plafond) | 0,48 | 0,81 | 1,6 s |

**Diagnostic** :
- La recherche ne se trompe jamais d'entreprise, trouve le bon DEU 3 fois sur 4, mais rarement la bonne page.
  R@20 ≫ R@5 : un tiers des preuves sont trouvées mais mal classées → reranker ; termes exacts des tableaux → BM25.
- Le LLM est fidèle (0,87) mais inexact (0,20) : il n'invente presque rien, il répond à partir de mauvais
  passages ou prend une **grandeur voisine** (branche / groupe, ajusté / publié, prévu / réalisé, comptes
  sociaux / consolidés). Quand les preuves sont là : 5 réponses justes sur 7, citations justes à 79 %.
  Pièges : 9/9. Faux refus : 0. → **le goulot d'étranglement est la recherche**.

**Leçons** :
- La qualité de la mesure pèse autant que le système : deux audits d'annotations = +12 points de R@5 sans
  toucher au code ; la devise ajoutée = −4 points d'exactitude. On répare la règle de mesure, dans les deux sens.
- Ne jamais faire confiance au format de sortie d'un LLM : crochets `【n】`, gras, `**Verdict** :`.
- Un LLM-juge se valide avant usage (calibration puis validation sur d'autres cas) ; un juge non validé
  aurait compté le pire cas de la baseline (q003) comme une réussite.
- Une métrique fausse ne plante pas, elle donne un chiffre plausible : tests indispensables (bugs `pass`,
  `continue`/`break`, `len(preuve)`, `somme == 0`).

**Limites** : 33 questions avec preuves (1 question ≈ 3 points) ; juge indulgent ; exactitude qui accepte un
nombre sans devise écrite ; pages des qualitatives probablement encore incomplètes.

**Bilan personnel** : écrit moi-même les métriques de recherche (`chunk_couvre_preuve`, `recall`,
`rang_reciproque`, `moyenne`), `ids_deja_faits`, `est_abstention`, `classer_reponse`, la relecture des
questions pilotes et qualitatives, et la validation des cas litigieux du juge. Écrits par l'assistant puis
expliqués : le jeu de questions et ses audits, `evaluer_question`, l'exactitude numérique, la précision des
citations, le juge et la plomberie des scripts. Fin de semaine : choix assumé d'utiliser davantage l'IA pour
avancer, en gardant la maîtrise des concepts (compte rendu des choix techniques).

### Prochaine étape
- Semaine 5 : retrieval avancé, une amélioration à la fois, mesurée avec `run_eval` (gratuit) puis, pour les
  configurations retenues, `generer_reponses` + `noter_reponses` + `juge` (quota Groq) :
  filtres par année / entreprise, recherche hybride BM25 + vecteurs (RRF), reranker, chunking structuré et
  contextual chunk headers. Comparer toujours aux scores de référence de la baseline ci-dessus.
