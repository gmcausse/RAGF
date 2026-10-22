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

### Choix 
- Pour anticiper les corrections de chiffres d'une année à l'autre, on va faire une table "faits_bruts" avec 10 colonnes et sans les faits textuels.
- Un fait sera identifié par l'entreprise, le concept, la periode et l'axe.
- une vue "faits" qui garde uniquement la plus récente avec la valeur la plus grande de "annee_rapport".

