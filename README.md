<div align="center">

# ASPIRE-STI-project

### Un tuteur intelligent qui apprend aux étudiants à écrire des requêtes SQL, en leur disant **pourquoi** leur requête est fausse

*Prototype de système tutoriel intelligent (STI) à base de contraintes, construit sur le modèle d'**ASPIRE** (Mitrovic et al., 2009).*

**Python 3.9+ · aucune installation de bibliothèque · fonctionne sans Internet · Windows, macOS, Linux**

</div>

![Le tuteur en action : l'élève a écrit une sous-requête, le tuteur repère précisément les deux erreurs](captures/06-sous-requete-requete-complete.png)

---

## Sommaire

1. [En deux minutes : de quoi s'agit-il ?](#1-en-deux-minutes--de-quoi-sagit-il-)
2. [Démarrer en 3 étapes](#2-démarrer-en-3-étapes)
3. [Comprendre l'idée : la modélisation par contraintes](#3-comprendre-lidée--la-modélisation-par-contraintes)
4. [Comment fonctionne le système](#4-comment-fonctionne-le-système)
   - [4.1 Vue d'ensemble](#41-vue-densemble--trois-rôles-un-moteur)
   - [4.2 Ce qui se passe quand l'élève clique sur « Soumettre »](#42-ce-qui-se-passe-quand-lélève-clique-sur--soumettre-)
   - [4.3 L'aide graduée sur 6 niveaux](#43-laide-graduée-sur-6-niveaux)
   - [4.4 Le modèle de l'étudiant et le choix du problème suivant](#44-le-modèle-de-létudiant-et-le-choix-du-problème-suivant)
   - [4.5 Comment le tuteur est fabriqué : l'atelier auteur](#45-comment-le-tuteur-est-fabriqué--latelier-auteur)
   - [4.6 Le tableau de bord de l'enseignant](#46-le-tableau-de-bord-de-lenseignant)
5. [Visite guidée, rôle par rôle](#5-visite-guidée-rôle-par-rôle)
6. [Scénario de démonstration pour la soutenance](#6-scénario-de-démonstration-pour-la-soutenance-4-minutes)
7. [Faire évoluer le projet](#7-faire-évoluer-le-projet)
8. [Sous le capot : code, données, tests](#8-sous-le-capot--code-données-tests)
9. [Limites connues et pistes](#9-limites-connues-et-pistes)
10. [Glossaire](#10-glossaire) · [Références](#11-références)

---

## 1. En deux minutes : de quoi s'agit-il ?

**Le problème.** Quand un étudiant écrit une requête SQL fausse, un correcteur classique lui dit
seulement « faux », ou lui montre un message d'erreur de la base de données qu'il ne comprend pas.
Un enseignant, lui, dirait : *« ta condition compare la ville à `Douala` sans apostrophes, donc
SQL croit que Douala est une colonne »*. Un enseignant ne peut pas être derrière chaque étudiant.

**La solution : un système tutoriel intelligent (STI).** Un logiciel qui, comme un enseignant :

| Ce que fait un bon enseignant | Ce que fait ASPIRE-Pro |
|---|---|
| Repère **l'erreur précise** et la clause où elle se trouve | compare la requête à un ensemble de **règles (contraintes)** et dit lesquelles sont violées |
| Donne d'abord un petit indice, puis de plus en plus d'aide | propose **6 niveaux d'aide**, du simple « faux » jusqu'à la solution |
| Sait ce que chaque élève maîtrise | tient un **modèle de l'étudiant** : une probabilité de maîtrise par règle et par notion |
| Choisit l'exercice suivant adapté | **choisit le problème** où l'élève a le plus à apprendre |
| Suit sa classe | offre un **tableau de bord** avec alertes et export Excel |

**Et ASPIRE dans tout ça ?** ASPIRE (Université de Canterbury, Nouvelle-Zélande) n'est pas un tuteur :
c'est un **atelier qui fabrique des tuteurs**. L'auteur décrit son domaine (les notions, les exercices,
les solutions) et ASPIRE **génère** les règles de syntaxe et **apprend** les règles de sens à partir
des solutions. Notre prototype reproduit cette démarche complète pour le domaine SQL : l'atelier auteur
**et** le tuteur qu'il produit.

> **En une phrase :** ASPIRE-Pro est un tuteur SQL qui explique les erreurs grâce à des contraintes,
> et dont les contraintes sont en grande partie produites automatiquement, comme dans ASPIRE.

### Les chiffres du prototype

| | |
|---|---|
| Exercices | **25 problèmes** sur 5 niveaux, base « Bibliothèque de Douala » (prix en FCFA) |
| Notions SQL | SELECT, WHERE, ORDER BY, DISTINCT, IN, LIKE, BETWEEN, jointures, COUNT/SUM/AVG/MIN/MAX, GROUP BY, HAVING, sous-requêtes, LIMIT |
| Règles de syntaxe | **25 contraintes générées** automatiquement depuis l'ontologie (S00 à S24) |
| Règles de sens | **31 contraintes apprises** à partir des solutions (A01 à A31), qui retrouvent **11 sur 11** des règles écrites à la main |
| Aide | 6 niveaux |
| Rôles | étudiant, enseignant, auteur |
| Tests | 22 tests automatiques (dont 92 cas de requêtes d'élèves) |

---

## 2. Démarrer en 3 étapes

### Étape 1 : installer Python (une seule fois)

Téléchargez Python sur <https://www.python.org/downloads/> et, **pendant l'installation, cochez la case
« Add python.exe to PATH »**. C'est la seule chose à installer.

### Étape 2 : récupérer le projet

- **Avec le zip** : faites un clic droit sur `ASPIRE-STI-project.zip`, puis « Extraire tout ».
- **Avec Git** : `git clone https://github.com/Freddy-Gity/ASPIRE-STI-project.git`
- **Depuis GitHub sans Git** : bouton vert **Code**, puis **Download ZIP**.

### Étape 3 : lancer

| Système | Ce qu'il faut faire |
|---|---|
| **Windows** | double-cliquer sur **`lancer.bat`** |
| Windows (terminal) | `py aspire.py` |
| macOS / Linux | `python3 aspire.py` ou `./lancer.sh` |

Une fenêtre noire s'ouvre (c'est le serveur : **ne la fermez pas**) et le navigateur s'ouvre tout seul
sur <http://127.0.0.1:8000>. Pour arrêter : **Ctrl+C** dans la fenêtre noire.

### Les comptes de démonstration

| Rôle | Identifiant | Mot de passe | Pour voir… |
|---|---|---|---|
| Étudiant (nouveau) | `etudiant` | `etudiant123` | le tuteur à partir de zéro |
| Étudiante avec un historique | `amina` | `amina123` | un modèle de l'étudiant déjà rempli |
| Enseignante | `prof` | `prof123` | le tableau de bord de la classe |
| Auteur du tuteur | `auteur` | `auteur123` | l'atelier qui fabrique le tuteur |

D'autres élèves fictifs remplissent la classe : `junior`, `brice`, `nadege`, `paul`, `carine`
(mot de passe = identifiant suivi de `123`). Un nouvel étudiant peut aussi créer son compte.

### Options utiles

| Commande | Effet |
|---|---|
| `py aspire.py --reset` | repart d'une base neuve (**à faire avant chaque démonstration**) |
| `py aspire.py --lan` | les téléphones et PC du même Wi-Fi peuvent se connecter (l'adresse s'affiche) |
| `py aspire.py --port 8080` | change le port |
| `py aspire.py --no-demo` | démarre sans les élèves fictifs |

<details>
<summary><b>Ça ne démarre pas ? (dépannage)</b></summary>

| Symptôme | Solution |
|---|---|
| « Python n'est pas installé » dans la fenêtre noire | réinstaller Python en cochant **Add python.exe to PATH**, puis relancer |
| La fenêtre se ferme tout de suite | ouvrir un terminal dans le dossier et taper `py aspire.py` pour lire le message |
| Le navigateur ne s'ouvre pas | ouvrir à la main l'adresse affichée dans la fenêtre noire |
| « Port déjà utilisé » | le programme choisit un autre port tout seul ; sinon `py aspire.py --port 8080` |
| Les données de démonstration sont « salies » | `py aspire.py --reset` |
| Windows Defender demande une autorisation réseau | « Autoriser » (nécessaire seulement avec `--lan`) |

</details>

---

## 3. Comprendre l'idée : la modélisation par contraintes

### Une analogie : le code de la route

Un examinateur du permis ne connaît pas *le* bon trajet : il y a mille façons correctes d'aller
d'un point A à un point B. Il vérifie plutôt des **règles** : *« si le feu est rouge, alors la voiture
est arrêtée »*. Chaque règle a deux parties :

- une **condition de pertinence** : *quand* la règle s'applique (« le feu est rouge ») ;
- une **condition de satisfaction** : ce qui doit *alors* être vrai (« la voiture est arrêtée »).

Si la règle s'applique et n'est pas respectée, l'examinateur sait exactement quoi dire.

C'est la **modélisation par contraintes** (*Constraint-Based Modelling*, Ohlsson 1992), à la base
de SQL-Tutor et d'ASPIRE. Le tuteur ne cherche pas à suivre le raisonnement de l'élève pas à pas :
il vérifie que **l'état de sa réponse** ne viole aucune règle.

### Deux exemples réels tirés du prototype

| | Contrainte **S07** (syntaxe) | Contrainte **A14** (sens) |
|---|---|---|
| Règle | Chaque condition du WHERE a la forme : attribut, opérateur, valeur | Le filtre compare à la bonne valeur |
| Pertinence | le WHERE contient une comparaison | l'énoncé demande un filtre sur cet attribut |
| Satisfaction | un côté est un attribut de la base, l'autre une valeur (texte entre apostrophes, nombre sans) | la valeur est celle de la solution idéale (ou une valeur équivalente) |
| Erreur détectée | `ville = Douala` | `prix >= 10000` au lieu de `prix > 10000` |
| Message à l'élève | « Dans « ville = Douala », Douala n'est pas un attribut : si c'est un texte, écrivez-le entre apostrophes ('Douala'). » | « La valeur comparée à prix n'est pas celle de l'énoncé. » |

### Deux familles de contraintes

| | **Syntaxiques** (S00 à S24) | **Sémantiques** (A01 à A31) |
|---|---|---|
| Question posée | La requête est-elle **bien écrite** ? | La requête répond-elle **à l'énoncé** ? |
| Besoin de la solution ? | Non : la requête seule suffit | Oui : on compare à la solution idéale |
| D'où viennent-elles ? | **générées** depuis l'ontologie | **apprises** à partir des solutions |
| Exemple | « Chaque table du FROM existe dans la base » | « Le résultat est trié sur les attributs demandés » |

### Pourquoi ne pas simplement exécuter la requête et comparer les résultats ?

Parce qu'une requête peut donner **le bon résultat par hasard**. Sur nos données, aucun livre ne coûte
exactement 10 000 FCFA : `prix >= 10000` et `prix > 10000` renvoient donc les mêmes lignes. Pourtant la
première est fausse, et le serait sur d'autres données. ASPIRE-Pro fait **les deux** : il exécute la
requête sur une vraie base SQLite **et** vérifie les contraintes. Quand les deux ne sont pas d'accord,
il l'explique à l'élève.

![Même résultat, mais requête fausse](captures/04-meme-resultat-mais-faux.png)

---

## 4. Comment fonctionne le système

### 4.1 Vue d'ensemble : trois rôles, un moteur

```mermaid
flowchart TB
    subgraph N["Navigateur : interface web"]
        direction LR
        E["👩‍🎓 Étudiant<br/>résout les exercices"]
        P["👩‍🏫 Enseignante<br/>suit la classe"]
        A["🛠️ Auteur<br/>fabrique le tuteur"]
    end
    subgraph S["Serveur Python : aspire.py"]
        direction LR
        T["Tuteur<br/>feedback · modèle de l'étudiant<br/>choix du problème · tableau de bord"]
        AT["Atelier auteur<br/>génération des contraintes syntaxiques<br/>apprentissage des contraintes sémantiques"]
        M["Moteur de contraintes<br/>analyse SQL · diagnostic"]
        T --> M
        AT -- "produit les contraintes" --> M
    end
    subgraph D["Bases SQLite : dossier data/"]
        direction LR
        D1[("aspire.db<br/>comptes · domaine · tentatives")]
        D2[("bibliotheque.db<br/>base d'exercice, lecture seule")]
    end
    E --> T
    P --> T
    A --> AT
    S --> D
```

| Bloc | Rôle | Équivalent dans ASPIRE |
|---|---|---|
| Atelier auteur | décrire le domaine, générer et apprendre les contraintes | ASPIRE-Author |
| Tuteur | diagnostiquer, aider, suivre l'élève, choisir l'exercice | ASPIRE-Tutor |
| Moteur de contraintes | vérifier chaque contrainte sur la réponse | moteur de diagnostic de SQL-Tutor |
| Tableau de bord | suivre la classe | outils enseignants d'ASPIRE |

### 4.2 Ce qui se passe quand l'élève clique sur « Soumettre »

Exemple : problème 4, *« Affichez le nom des adhérents qui habitent à Douala, classés par ordre
alphabétique »*. L'élève écrit `WHERE ville = Douala`.

```mermaid
sequenceDiagram
    autonumber
    actor E as Élève
    participant Tuteur
    participant Moteur as Moteur de contraintes
    participant Base as Base d’exercice (SQLite)
    participant Modele as Modèle de l’étudiant
    E->>Tuteur: SELECT nom / FROM adherent / WHERE ville = Douala
    Tuteur->>Moteur: analyser la requête
    Note over Moteur: 1. Découpage et analyse SQL<br/>2. Forme canonique (alias résolus,<br/>BETWEEN → deux bornes, JOIN ON = WHERE…)
    Moteur->>Moteur: vérifier les 25 contraintes syntaxiques
    Moteur->>Moteur: comparer à la solution idéale la plus proche<br/>(contraintes sémantiques)
    Moteur-->>Tuteur: violées : S07, A11, A12, A26
    Tuteur->>Base: exécuter la requête (lecture seule, 2 s max)
    Base-->>Tuteur: erreur traduite : « La colonne Douala n’existe pas »
    Tuteur->>Modele: mettre à jour la maîtrise de chaque contrainte
    Tuteur-->>E: aide du niveau choisi + résultat obtenu / attendu
```

Points importants :
- **Plusieurs solutions correctes** : un problème peut avoir plusieurs solutions idéales ; l'élève est
  comparé à **la plus proche**. Une requête écrite autrement que la solution (autre ordre des colonnes,
  `JOIN … ON` au lieu d'une jointure dans le WHERE, `BETWEEN`, alias…) est acceptée.
- **Sécurité** : la requête de l'élève est exécutée dans une base ouverte **en lecture seule**, une seule
  instruction, 2 secondes et 200 lignes au plus. `DROP TABLE` ou `DELETE` sont refusés.
- **Saisie libre** : l'élève peut remplir les 6 cases (SELECT, FROM, WHERE, GROUP BY, HAVING, ORDER BY)
  comme dans SQL-Tutor, ou écrire la requête complète que le tuteur découpe lui-même.

### 4.3 L'aide graduée sur 6 niveaux

Reprise de SQL-Tutor et d'ASPIRE : on donne d'abord **peu** d'aide, pour que l'élève cherche lui-même.
En mode automatique, le niveau monte d'un cran à chaque essai sur le même problème.
Voici les 6 réponses réelles du tuteur pour `WHERE ville = Douala` (sans ORDER BY) :

| Niveau | Nom | Ce que voit l'élève |
|---|---|---|
| 1 | Vérification rapide | « Ce n'est pas encore correct. Essayez encore. » |
| 2 | Signal d'erreur | « Il y a une erreur dans : WHERE, ORDER BY. » (les cases fautives sont colorées) |
| 3 | Indice | « Une condition du WHERE est mal écrite. » |
| 4 | Indice détaillé | « Dans « ville = Douala », Douala n'est pas un attribut : si c'est un texte, écrivez-le entre apostrophes ('Douala'). » |
| 5 | Toutes les erreurs | la liste des 4 contraintes violées, avec leur identifiant |
| 6 | Solution complète | `SELECT nom FROM adherent WHERE ville = 'Douala' ORDER BY nom ASC` |

![Aide de niveau 4 et erreur SQLite](captures/02-indice-detaille-et-erreur-sqlite.png)

### 4.4 Le modèle de l'étudiant et le choix du problème suivant

**Ce que le tuteur retient.** Pour chaque élève et chaque contrainte, une probabilité que l'élève
**maîtrise** la règle. Elle est mise à jour à chaque tentative par le *Bayesian Knowledge Tracing*
(Corbett et Anderson, 1995), qui tient compte du fait qu'un élève peut **réussir par chance** ou
**échouer par inattention**.

| Paramètre | Valeur | Sens |
|---|---|---|
| Maîtrise de départ | 0,20 | on suppose au départ que l'élève connaît peu la règle |
| Apprentissage | 0,08 | chance d'apprendre la règle à chaque occasion |
| Inattention | 0,10 | chance de violer une règle pourtant maîtrisée |
| Chance | 0,30 | chance de respecter une règle sans la maîtriser |
| Seuil « maîtrisée » | 0,85 | |

**Exemple chiffré** pour une contrainte, sur 5 essais successifs :

| Essai | Respectée ? | Maîtrise estimée |
|---|---|---|
| départ | | 20 % |
| 1 | oui | 47 % |
| 2 | oui | 75 % |
| 3 | **non** | 36 % |
| 4 | oui | 66 % |
| 5 | oui | **86 % → maîtrisée** |

Les probabilités sont ensuite regroupées **par notion** (SELECT, WHERE, Jointure, GROUP BY…) pour
l'affichage : ce sont les barres « Ce que le tuteur sait de vous ».

**Le choix du problème suivant** (bouton « Choix du tuteur ») :

```mermaid
flowchart TD
    A[Problèmes non résolus] --> B{"Niveau ≤ niveau le plus facile restant + 1 ?"}
    B -- non --> X[écarté pour l'instant]
    B -- oui --> C["Score = moyenne de (1 − maîtrise)<br/>sur les contraintes que le problème met en jeu"]
    C --> D[Problème au score le plus élevé]
    D --> E["Explication donnée à l'élève :<br/>« Choisi pour retravailler la notion Jointure (44 %) »"]
```

Autrement dit : le tuteur propose l'exercice **où l'élève a le plus à apprendre**, sans le faire sauter
trop loin en difficulté.

![Modèle de l'étudiant et choix du tuteur](captures/08-amina-modele-bayesien.png)

### 4.5 Comment le tuteur est fabriqué : l'atelier auteur

C'est le cœur d'ASPIRE : **l'auteur n'écrit pas les contraintes à la main**, il décrit son domaine.

```mermaid
flowchart LR
    O["1. Ontologie<br/>notions et propriétés"] --> G["Génération<br/>automatique"]
    G --> S["Contraintes<br/>syntaxiques<br/>S00–S24"]
    D["2. Données<br/>base d'exercice"] --> V
    P["3. Problèmes<br/>énoncés + solutions<br/>idéales"] --> V["Vérification<br/>des solutions"]
    V --> L["Apprentissage<br/>sur les paires<br/>de solutions"]
    L --> M["Contraintes<br/>sémantiques<br/>A01–A31"]
    S --> T(("Tuteur<br/>prêt"))
    M --> T
```

#### a) Contraintes syntaxiques générées depuis l'ontologie

L'ontologie décrit les notions du domaine (Table, Attribut, Condition, Tri, Agrégat, Groupement,
Jointure, Sous-requête…) et leurs **propriétés**. Chaque propriété a un **genre** qui dit au générateur
quelle règle produire :

| Concept · propriété | Genre | Contrainte générée |
|---|---|---|
| Table · nom | référence (au schéma) | **S06** : chaque table du FROM existe dans la base |
| Attribut · table | relation (avec le FROM) | **S03** : chaque attribut du SELECT appartient à une table du FROM |
| Condition · opérateur | énumération `= <> < > <= >=` | **S08** : l'opérateur fait partie de la liste |
| Tri · sens | énumération `ASC DESC` | **S10** : le sens d'un tri est ASC ou DESC |
| Agrégat · contexte | interdit dans WHERE | **S21** : pas de fonction d'agrégat dans le WHERE |
| Groupement · dépendance | dépendance de groupement | **S15** : chaque attribut du SELECT est groupé ou agrégé |

**Démonstration** : dans l'onglet *Ontologie*, retirez `DESC` des valeurs de *Tri · sens*, cliquez sur
*Prévisualiser* : le tuteur montre la contrainte modifiée **et** les solutions de problèmes qui
deviendraient invalides.

![L'éditeur d'ontologie](captures/12-auteur-ontologie.png)

#### b) Contraintes sémantiques apprises à partir des solutions

C'est l'apport le plus original d'ASPIRE (Suraweera, Mitrovic, Martin). L'algorithme fonctionne en
quatre temps :

```mermaid
flowchart TD
    H["① Hypothèses<br/>Pour chaque concept vu dans les solutions,<br/>proposer des contraintes très précises :<br/>présence, détails (opérateur, valeur, sens…), absence"]
    H --> P["② Confrontation aux paires<br/>Pour chaque problème à plusieurs solutions,<br/>prendre la solution 1 comme « élève »<br/>et la solution 2 comme « idéale »"]
    P --> Q{"Une contrainte refuse<br/>une solution correcte ?"}
    Q -- non --> OK["La contrainte est gardée"]
    Q -- oui --> GEN["③ Généralisation<br/>essayer une règle d'équivalence<br/>qui réconcilie les deux solutions"]
    GEN --> R{"Une généralisation<br/>suffit ?"}
    R -- oui --> OK2["Contrainte gardée,<br/>généralisation retenue"]
    R -- non --> STR["④ Stratégies différentes<br/>les deux solutions restent<br/>deux idéales séparées"]
```

**Exemple réel (problème 3)** : *« Affichez les livres publiés à partir de l'an 2000 »*. L'auteur a donné
deux solutions : `annee >= 2000` et `annee > 1999`. La contrainte précise « le filtre utilise l'opérateur
`>=` » refuse la seconde. L'algorithme essaie alors ses règles d'équivalence et retient :
**« sur un attribut entier, `x > 1999` équivaut à `x >= 2000` »**. Désormais un élève qui écrit
`annee > 1999` est accepté, sans que personne ait écrit cette règle.

Les trois généralisations apprises sur nos 25 problèmes :

| Appris sur | Généralisation |
|---|---|
| Problème 3 | Bornes entières équivalentes (`> 1999` ≡ `>= 2000`) |
| Problème 8 | Bornes de dates équivalentes (`> '2025-12-31'` ≡ `>= '2026-01-01'`) |
| Problème 17 | `COUNT(colonne)` ≡ `COUNT(*)` sur une colonne obligatoire |

Et deux problèmes à **stratégies différentes** détectés : le 22 (sous-requête **ou** jointure) et le 24
(`NOT IN` **ou** `NOT EXISTS`).

**Résultat mesurable** : les 31 contraintes apprises retrouvent **les 11 contraintes écrites à la main**
du premier prototype, et en ajoutent pour DISTINCT, GROUP BY, HAVING, sous-requêtes et LIMIT.
L'onglet *Apprentissage* compare les verdicts des deux jeux sur les vraies tentatives des élèves
(environ 96 % d'accord) et montre les désaccords : par exemple un HAVING oublié, que seules les
contraintes apprises détectent.

![Page d'apprentissage](captures/15-auteur-apprentissage.png)

### 4.6 Le tableau de bord de l'enseignant

| Élément | À quoi ça sert |
|---|---|
| Indicateurs | élèves actifs, tentatives, taux de réussite, problèmes résolus en moyenne |
| **Alertes** | élève bloqué (3 essais sans succès sur un problème), notion sous 50 % de maîtrise |
| Activité sur 14 jours | voir si la classe travaille |
| **Carte de chaleur** élèves × notions | repérer d'un coup d'œil qui a besoin d'aide, et sur quoi |
| Réussite par problème | repérer les exercices trop durs |
| Erreurs les plus fréquentes | savoir quelle notion reprendre en classe |
| Fiche élève | courbe de progression, points faibles, problème conseillé |
| Export CSV | ouvrir les résultats dans Excel |

![Tableau de bord de la classe](captures/09-enseignant-classe.png)

---

## 5. Visite guidée, rôle par rôle

### 👩‍🎓 Côté étudiant (`etudiant` / `etudiant123`)

1. Choisissez un problème dans la liste de droite (ou cliquez sur **Choix du tuteur**).
2. Écrivez votre requête dans les cases, ou passez en **Requête complète**.
3. **Exécuter** lance la requête sur la base sans être noté ; **Soumettre au tuteur** la fait évaluer.
4. Lisez l'aide, corrigez, resoumettez : l'aide devient plus précise à chaque essai.
5. Dépliez **Voir la base de données** pour consulter les tables et leurs colonnes.

| | |
|---|---|
| ![](captures/03-correct-resultat-execute.png) | ![](captures/05-groupby-having-manquant.png) |
| Requête correcte : résultat exécuté et comparé | GROUP BY sans HAVING : le tuteur l'indique |

### 👩‍🏫 Côté enseignante (`prof` / `prof123`)

1. **Tableau de bord** : regardez d'abord les alertes, puis la carte de chaleur.
2. Cliquez sur un élève pour sa fiche détaillée.
3. **Exporter en CSV** pour Excel.
4. L'onglet **Domaine et contraintes** montre l'atelier en lecture seule.

![Fiche d'un élève](captures/10-enseignant-eleve.png)

### 🛠️ Côté auteur (`auteur` / `auteur123`)

Les onglets suivent les étapes d'ASPIRE :

| Onglet | Ce qu'on y fait |
|---|---|
| Vue d'ensemble | les étapes de construction du tuteur et leur état |
| 1. Ontologie | modifier concepts, propriétés et genres ; prévisualiser les contraintes |
| 2. Données | modifier le script SQL de la base d'exercice |
| 3. Problèmes | créer, modifier, supprimer des problèmes et leurs solutions idéales |
| 4. Contraintes | voir toutes les contraintes ; choisir le jeu sémantique utilisé (appris ou écrit) |
| 5. Apprentissage | journal de l'apprentissage, généralisations, comparaison des deux jeux |

| | |
|---|---|
| ![](captures/13-auteur-nouveau-probleme.png) | ![](captures/14-auteur-contraintes.png) |
| Création d'un problème, solution vérifiée sur la base | Contraintes générées et apprises |

---

## 6. Scénario de démonstration pour la soutenance (4 minutes)

**Avant de commencer** : `py aspire.py --reset`, navigateur en plein écran, zoom à 110 %.

| Temps | Compte | Action | Message à faire passer |
|---|---|---|---|
| 0:00 | `etudiant` | Problème 4 : `ville = Douala` sans apostrophes, aide niveau 4 | Le tuteur dit **où** et **pourquoi**, pas seulement « faux » |
| 0:40 | | Corriger, soumettre | La requête est **exécutée** sur une vraie base |
| 1:00 | | Problème 2 : `prix >= 10000` | Même résultat, mais refusé : les contraintes voient ce que l'exécution ne voit pas |
| 1:30 | | Problème 21 : oublier HAVING, puis **Choix du tuteur** | Notions avancées ; le tuteur choisit l'exercice selon le modèle de l'élève |
| 2:10 | `prof` | Alertes, carte de chaleur, fiche d'un élève | L'enseignant voit qui est bloqué et sur quoi |
| 2:50 | `auteur` | Onglet Apprentissage : généralisations, 11/11 retrouvées | Les règles de sens sont **apprises**, comme dans ASPIRE |
| 3:30 | | Onglet Problèmes : créer un problème à 2 solutions, enregistrer | Ajouter un exercice ne demande **aucune programmation** |

---

## 7. Faire évoluer le projet

### Ajouter un exercice (sans programmer)

1. Connectez-vous en `auteur`, onglet **3. Problèmes**, **Nouveau problème**.
2. Donnez un titre, un niveau, un énoncé **précis** (le tuteur ne lit pas l'énoncé : il compare aux solutions).
3. Saisissez la solution idéale, cliquez **Vérifier les solutions** : elle est exécutée sur la base.
4. **Conseil** : ajoutez une **deuxième solution correcte écrite autrement** (`>` au lieu de `>=`,
   jointure au lieu de sous-requête…). C'est ce qui permet à l'apprentissage de généraliser.
5. **Enregistrer** : les contraintes sont réapprises automatiquement.
6. Testez en `etudiant` avec une réponse juste et une réponse fausse.

### Modifier la base d'exercice

Onglet **2. Données** : le script SQL (CREATE TABLE + INSERT) est modifiable. Le schéma est relu
automatiquement. Attention : un problème dont la solution ne s'exécute plus est signalé.

### Changer les données de départ

Tout le domaine initial (schéma, données, ontologie, 25 problèmes, élèves fictifs) est dans
`aspire/seed_domain.py`. Après modification : `py aspire.py --reset`.

### Ajouter une nouvelle notion SQL (pour les développeurs)

| Étape | Fichier |
|---|---|
| 1. Reconnaître la syntaxe | `aspire/sqlparse.py` (analyseur) |
| 2. Produire les éléments canoniques du nouveau concept | `aspire/analysis.py` (`canonical`) |
| 3. Ajouter le concept et ses propriétés à l'ontologie | `aspire/seed_domain.py` (`ONTOLOGY`) |
| 4. Si un nouveau *genre* est nécessaire, son modèle de contrainte | `aspire/engine.py` (`generate_syntactic`) |
| 5. Ajouter des problèmes et des cas de test | `seed_domain.py`, `tests/cases_extended.json` |
| 6. Vérifier | `python -m unittest discover -s tests -v` |

### Conseils pour travailler en groupe

- Toujours lancer les tests avant de pousser une modification sur GitHub.
- Un cas de test = une vraie erreur d'élève : `[numéro du problème, {clauses}, attendu vrai/faux, "description"]`
  dans `tests/cases_extended.json`.
- Garder `--reset` pour la démo : les tentatives faites pendant les répétitions restent sinon en base.

---

## 8. Sous le capot : code, données, tests

### Organisation des fichiers

```
ASPIRE-STI-project/
├── aspire.py              point d'entrée : py aspire.py
├── lancer.bat / lancer.sh lancement en double-clic
├── aspire/
│   ├── sqlparse.py        analyseur SQL (sous-ensemble de SELECT), découpage en clauses
│   ├── analysis.py        forme canonique d'une requête, normalisations
│   ├── engine.py          contraintes : génération, diagnostic, feedback sur 6 niveaux
│   ├── learning.py        apprentissage des contraintes sémantiques
│   ├── practice.py        base d'exercice : exécution sécurisée, comparaison des résultats
│   ├── tutor.py           modèle de l'étudiant, choix du problème, vues enseignant et auteur
│   ├── db.py              base de l'application (comptes, sessions, domaine, tentatives)
│   ├── server.py          serveur HTTP et API JSON
│   └── seed_domain.py     domaine de départ : schéma, données, ontologie, problèmes, élèves fictifs
├── static/                interface web (HTML, CSS, JavaScript sans framework)
├── tests/                 tests automatiques et cas de requêtes
├── captures/              captures d'écran
├── aspire-lite/           premier prototype (une seule page HTML, à ouvrir dans le navigateur)
└── data/                  créé au premier lancement (non versionné)
```

### La base d'exercice « Bibliothèque de Douala »

```mermaid
erDiagram
    AUTEUR ||--o{ LIVRE : "écrit"
    LIVRE ||--o{ EMPRUNT : "est emprunté"
    ADHERENT ||--o{ EMPRUNT : "emprunte"
    AUTEUR {
        int id_auteur PK
        text nom
        text pays
    }
    LIVRE {
        int id_livre PK
        text titre
        int annee
        int prix "en FCFA"
        int id_auteur FK
    }
    ADHERENT {
        int id_adherent PK
        text nom
        text ville
    }
    EMPRUNT {
        int id_emprunt PK
        int id_livre FK
        int id_adherent FK
        text date_emprunt
    }
```

11 auteurs africains, 22 livres, 10 adhérents (Douala, Yaoundé, Bafoussam, Garoua, Kribi, Limbé), 14 emprunts.

### Choix techniques

| Choix | Raison |
|---|---|
| Python, bibliothèque standard uniquement | rien à installer, fonctionne sur n'importe quel PC de l'école |
| SQLite | une vraie base de données dans un simple fichier |
| Analyseur SQL écrit à la main | pour comprendre la structure de la requête, pas seulement l'exécuter |
| Interface en JavaScript sans framework | aucun outil de compilation, code lisible |
| Mots de passe hachés (PBKDF2), cookie de session HttpOnly | bonnes pratiques de base |

### Les tests

```
python -m unittest discover -s tests -v
```

**22 tests** vérifient : les 44 cas de référence avec les deux jeux de contraintes (écrites et apprises),
48 cas sur les notions avancées, l'acceptation de toutes les solutions idéales, les résultats de
l'apprentissage (11/11, généralisations, stratégies), les comptes et les rôles, la persistance,
la sécurité de l'exécution, l'atelier auteur et l'export enseignant.

Parcours complet dans un navigateur avec captures (optionnel, Node.js et Playwright) :
`node tests/shots.js http://127.0.0.1:8000 captures`

---

## 9. Limites connues et pistes

| Limite | Piste |
|---|---|
| Sous-ensemble de SQL (pas de UNION, CASE, fonctions de date, requêtes de modification) | étendre l'analyseur et l'ontologie (voir section 7) |
| Un seul domaine (SQL, bibliothèque) | l'architecture sépare domaine et moteur : un autre domaine demanderait un autre analyseur |
| Les généralisations possibles sont une liste fixe (3 règles) | ajouter d'autres règles d'équivalence dans `aspire/analysis.py` |
| Messages d'aide en français seulement | les textes sont regroupés dans `engine.py`, faciles à traduire |
| Pas d'évaluation auprès de vrais élèves | une expérimentation en TP mesurerait l'effet sur l'apprentissage |
| Serveur local (pas d'hébergement) | `--lan` permet une séance en salle sur le même Wi-Fi |

---

## 10. Glossaire

| Terme | Définition |
|---|---|
| **STI** | Système tutoriel intelligent : logiciel qui adapte son enseignement à chaque élève |
| **Contrainte** | règle « si (pertinence) alors (satisfaction) » sur la réponse de l'élève |
| **CBM** | *Constraint-Based Modelling*, modélisation de l'élève par contraintes (Ohlsson) |
| **Ontologie** | description structurée des notions du domaine et de leurs propriétés |
| **Genre** (d'une propriété) | type de propriété (référence, relation, énumération…) qui détermine la contrainte générée |
| **Solution idéale** | solution correcte donnée par l'auteur, servant de référence |
| **Généralisation** | règle d'équivalence apprise (ex. `> 1999` ≡ `>= 2000`) |
| **Modèle de l'étudiant** | ce que le tuteur sait de l'élève : probabilité de maîtrise de chaque contrainte |
| **BKT** | *Bayesian Knowledge Tracing*, méthode de mise à jour de ces probabilités |
| **Forme canonique** | représentation normalisée d'une requête, indépendante de la façon de l'écrire |

---

## 11. Références

- Mitrovic, A., Martin, B., Suraweera, P., Zakharov, K., Milik, N., Holland, J., McGuigan, N. (2009).
  *ASPIRE: An Authoring System and Deployment Environment for Constraint-Based Tutors.*
  International Journal of Artificial Intelligence in Education, 19(2), 155–188.
- Suraweera, P., Mitrovic, A., Martin, B. (2010). *Widening the Knowledge Acquisition Bottleneck for
  Constraint-Based Tutors.* International Journal of Artificial Intelligence in Education, 20(2), 137–173.
- Mitrovic, A. (2003). *An Intelligent SQL Tutor on the Web.* International Journal of Artificial
  Intelligence in Education, 13(2-4), 173–197.
- Ohlsson, S. (1992). *Constraint-Based Student Modelling.* Journal of Artificial Intelligence in Education, 3(4), 429–447.
- Corbett, A. T., Anderson, J. R. (1995). *Knowledge Tracing: Modeling the Acquisition of Procedural
  Knowledge.* User Modeling and User-Adapted Interaction, 4(4), 253–278.
- Mayo, M., Mitrovic, A. (2001). *Optimising ITS Behaviour with Bayesian Networks and Decision Theory.*
  International Journal of Artificial Intelligence in Education, 12, 124–153.
