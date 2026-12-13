# ASPIRE-STI-project — ASPIRE-Pro, tuteur intelligent à contraintes pour SQL

Prototype de système tutoriel intelligent (STI) construit sur l'architecture d'**ASPIRE**
(Mitrovic, Martin, Suraweera et al., 2009) : un environnement auteur qui produit un
tuteur à base de contraintes, et le tuteur lui-même. Domaine : écrire des requêtes SQL
sur la base d'une bibliothèque de Douala (prix en FCFA).

Le dépôt contient aussi le premier prototype, **ASPIRE-Lite** (une seule page HTML),
dans `aspire-lite/`.

![Le tuteur](captures/06-sous-requete-requete-complete.png)

## 1. Lancer l'application

Il faut seulement **Python 3.9 ou plus récent**. Aucune bibliothèque à installer, pas d'Internet.

| Système | Commande |
|---|---|
| Windows | double-cliquer sur **`lancer.bat`** |
| Windows (terminal) | `py aspire.py` |
| macOS / Linux | `python3 aspire.py` (ou `./lancer.sh`) |

Le navigateur s'ouvre sur http://127.0.0.1:8000. Pour arrêter : Ctrl+C dans la fenêtre noire.

Python absent ? L'installer depuis https://www.python.org/downloads/ en cochant
**« Add python.exe to PATH »**, puis relancer `lancer.bat`.

### Comptes de démonstration

| Rôle | Identifiant | Mot de passe | Ce qu'on y voit |
|---|---|---|---|
| Étudiant (vierge) | `etudiant` | `etudiant123` | les 25 exercices, aucun historique |
| Étudiante avec historique | `amina` | `amina123` | modèle de l'étudiant déjà rempli |
| Enseignante | `prof` | `prof123` | tableau de bord de la classe, atelier en lecture |
| Auteur du tuteur | `auteur` | `auteur123` | atelier auteur complet (modification) |

Autres élèves fictifs : `junior`, `brice`, `nadege`, `paul`, `carine` (mot de passe = identifiant + `123`).
Un étudiant peut aussi créer son compte depuis la page de connexion.

### Options

- `py aspire.py --reset` : repartir d'une base neuve (**à faire avant la démo**).
- `py aspire.py --lan` : les téléphones et PC du même Wi-Fi peuvent se connecter ; l'adresse s'affiche au démarrage.
- `py aspire.py --port 8080` : changer de port (sinon un port libre est choisi).
- `py aspire.py --no-demo` : sans les élèves fictifs.

## 2. Ce que fait le prototype

### Le tuteur (espace étudiant)
- **25 problèmes sur 5 niveaux** : SELECT, WHERE, ORDER BY, DISTINCT, IN, LIKE, BETWEEN,
  jointures (dans le WHERE ou avec `JOIN … ON`), COUNT / SUM / AVG / MIN / MAX,
  **GROUP BY, HAVING, sous-requêtes** (IN, NOT IN, NOT EXISTS, sous-requête scalaire), LIMIT.
- Saisie **par clauses** (6 cases, comme SQL-Tutor) ou **requête complète** que le tuteur découpe.
- **Diagnostic par contraintes** : chaque contrainte a une condition de pertinence et une
  condition de satisfaction ; le tuteur dit *quelle règle* est violée et *où*.
- **Aide graduée sur 6 niveaux** (correct/faux → clause fautive → indice → indice détaillé →
  toutes les erreurs → solution), qui monte automatiquement à chaque essai.
- **Vraie base SQLite** : la requête est exécutée, son résultat comparé au résultat attendu.
  Le tuteur détecte une requête qui donne le bon résultat *par hasard* (ex. `prix >= 10000`
  au lieu de `prix > 10000`) et l'explique.
- **Normalisations** : `JOIN … ON` = jointure dans le WHERE, BETWEEN = deux bornes,
  OR d'égalités = IN, NOT poussé (De Morgan), comparaisons retournées, alias résolus.
- **Modèle de l'étudiant probabiliste** (Bayesian Knowledge Tracing sur chaque contrainte),
  agrégé par notion.
- **Choix du problème suivant** : le tuteur classe les problèmes selon les contraintes que
  l'élève maîtrise le moins, sans sauter de plus d'un niveau.

### L'atelier auteur (≈ ASPIRE-Author)
1. **Ontologie** éditable : concepts, propriétés et leur *genre* (référence, relation,
   énumération, type…). Prévisualisation des contraintes ajoutées/retirées avant d'enregistrer.
2. **Données** : le script SQL de la base d'exercice, modifiable ; le schéma est relu automatiquement.
3. **Problèmes** : énoncé + une ou plusieurs solutions idéales, vérifiées sur la base.
4. **Contraintes syntaxiques générées** depuis l'ontologie (S00–S24).
5. **Contraintes sémantiques apprises** à partir des solutions (A01…) : le système propose
   des contraintes très précises, les confronte à chaque **paire de solutions** d'un même
   problème et les **généralise** quand elles refusent une solution correcte
   (ex. `annee > 1999` ≡ `annee >= 2000`, `COUNT(colonne)` ≡ `COUNT(*)`).
   Il détecte aussi les problèmes à **stratégies différentes** (sous-requête vs jointure).
   Résultat : 31 contraintes apprises, qui retrouvent **les 11 contraintes écrites à la main**
   d'ASPIRE-Lite ; on peut basculer le tuteur entre les deux jeux et comparer leurs verdicts.

### Le tableau de bord enseignant
- Indicateurs de la classe, **alertes** (élève bloqué après 3 essais, notion sous 50 %),
  activité des 14 derniers jours, carte de chaleur élèves × notions, taux de réussite
  par problème, erreurs les plus fréquentes.
- Fiche par élève : courbe de progression, points faibles, problème conseillé.
- **Export CSV** (ouvrable dans Excel).

## 3. Scénario de démo (4 minutes)

1. `py aspire.py --reset`, se connecter en **etudiant**.
2. Problème 4 : `ville = Douala` sans apostrophes → aide niveau 4 ; corriger → résultat exécuté.
3. Problème 2 : `prix >= 10000` → même résultat que l'attendu, mais refusé : la contrainte voit ce que l'exécution ne voit pas.
4. Problème 21 : oublier le HAVING → « Il manque une condition sur les groupes ». Puis « Choix du tuteur ».
5. Se connecter en **prof** : alertes, carte de chaleur, fiche d'un élève, export CSV.
6. Se connecter en **auteur** : onglet Problèmes → créer un problème avec deux solutions → onglet Apprentissage : journal, généralisations, 11/11 contraintes retrouvées.

Les captures de chaque étape sont dans `captures/`.

## 4. Organisation du code

```
aspire.py              point d'entrée
lancer.bat / lancer.sh lancement en double-clic
aspire/sqlparse.py     analyseur SQL (sous-ensemble de SELECT), découpage en clauses
aspire/analysis.py     forme canonique d'une requête (éléments par concept), normalisations
aspire/engine.py       contraintes : génération depuis l'ontologie, diagnostic, feedback
aspire/learning.py     apprentissage des contraintes sémantiques à partir des solutions
aspire/practice.py     base d'exercice : exécution sécurisée, comparaison des résultats
aspire/tutor.py        modèle de l'étudiant (BKT), choix du problème, vues enseignant et auteur
aspire/db.py           base de l'application (comptes, sessions, domaine, tentatives)
aspire/server.py       serveur HTTP et API JSON
aspire/seed_domain.py  domaine de départ : schéma, données, ontologie, 25 problèmes, élèves fictifs
static/                interface web (HTML, CSS, JavaScript sans framework)
tests/                 tests automatiques
captures/              captures d'écran
aspire-lite/           premier prototype (une page HTML)
```

Les données sont dans `data/` (créé au premier lancement) : `aspire.db` (application) et
`bibliotheque.db` (base d'exercice, ouverte en lecture seule pendant les exercices :
une seule instruction, lecture uniquement, 2 s et 200 lignes au plus).

## 5. Tests

```
python -m unittest discover -s tests -v
```

22 tests : les 44 cas de référence avec les deux jeux de contraintes (écrites et apprises),
48 cas sur les notions ajoutées, toutes les solutions idéales acceptées, l'apprentissage
(11/11, généralisations, stratégies), les comptes et les rôles, la persistance,
l'exécution sécurisée, l'atelier auteur et l'export enseignant.

Parcours complet dans un navigateur et captures (optionnel, Node + Playwright) :
`node tests/shots.js http://127.0.0.1:8000 captures`.

## Référence

Mitrovic, A., Martin, B., Suraweera, P., Zakharov, K., Milik, N., Holland, J., McGuigan, N. (2009).
*ASPIRE: An Authoring System and Deployment Environment for Constraint-Based Tutors.*
International Journal of Artificial Intelligence in Education, 19(2), 155–188.
