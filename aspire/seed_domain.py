"""Domaine de départ « Requêtes SQL – Bibliothèque » : schéma, données d'exercice, ontologie
et problèmes. Ces données sont copiées dans la base de l'application au premier lancement ;
l'espace auteur pourra ensuite les modifier."""

DOMAIN_NAME = "Requêtes SQL – Bibliothèque de Douala"

# Types logiques utilisés par le tuteur (nombre / texte)
SCHEMA = {
    "livre": {"id_livre": "nombre", "titre": "texte", "annee": "nombre", "prix": "nombre", "id_auteur": "nombre"},
    "auteur": {"id_auteur": "nombre", "nom": "texte", "pays": "texte"},
    "adherent": {"id_adherent": "nombre", "nom": "texte", "ville": "texte"},
    "emprunt": {"id_emprunt": "nombre", "id_livre": "nombre", "id_adherent": "nombre", "date_emprunt": "texte"},
}

# Base d'exercice réelle (SQLite) : les requêtes de l'élève y sont exécutées.
# Les textes sont en COLLATE NOCASE pour que 'douala' et 'Douala' donnent le même résultat,
# comme le tuteur, qui accepte les deux.
PRACTICE_SQL = """
CREATE TABLE auteur (
  id_auteur INTEGER PRIMARY KEY,
  nom  TEXT NOT NULL COLLATE NOCASE,
  pays TEXT NOT NULL COLLATE NOCASE
);
CREATE TABLE livre (
  id_livre  INTEGER PRIMARY KEY,
  titre     TEXT NOT NULL COLLATE NOCASE,
  annee     INTEGER NOT NULL,
  prix      INTEGER NOT NULL,           -- en FCFA
  id_auteur INTEGER NOT NULL REFERENCES auteur(id_auteur)
);
CREATE TABLE adherent (
  id_adherent INTEGER PRIMARY KEY,
  nom   TEXT NOT NULL COLLATE NOCASE,
  ville TEXT NOT NULL COLLATE NOCASE
);
CREATE TABLE emprunt (
  id_emprunt   INTEGER PRIMARY KEY,
  id_livre     INTEGER NOT NULL REFERENCES livre(id_livre),
  id_adherent  INTEGER NOT NULL REFERENCES adherent(id_adherent),
  date_emprunt TEXT NOT NULL            -- AAAA-MM-JJ
);

INSERT INTO auteur VALUES
 (1,'Mongo Beti','Cameroun'), (2,'Ferdinand Oyono','Cameroun'), (3,'Calixthe Beyala','Cameroun'),
 (4,'Léonora Miano','Cameroun'), (5,'Djaïli Amadou Amal','Cameroun'), (6,'Cheikh Hamidou Kane','Sénégal'),
 (7,'Mariama Bâ','Sénégal'), (8,'Ahmadou Kourouma','Côte d''Ivoire'), (9,'Chimamanda Ngozi Adichie','Nigeria'),
 (10,'Camara Laye','Guinée'), (11,'Gaël Faye','France');

INSERT INTO livre VALUES
 (1,'Ville cruelle',1954,3500,1), (2,'Mission terminée',1957,4000,1), (3,'Perpétue',1974,6500,1),
 (4,'Une vie de boy',1956,3000,2), (5,'Le Vieux Nègre et la médaille',1956,4500,2),
 (6,'C''est le soleil qui m''a brûlée',1987,7000,3), (7,'Assèze l''Africaine',1994,9500,3), (8,'Les Honneurs perdus',1996,11000,3),
 (9,'L''Intérieur de la nuit',2005,12500,4), (10,'Contours du jour qui vient',2006,13000,4), (11,'La Saison de l''ombre',2013,15000,4),
 (12,'Rouge impératrice',2019,18000,4), (13,'Munyal, les larmes de la patience',2017,9000,5), (14,'Les Impatientes',2020,12000,5),
 (15,'L''Aventure ambiguë',1961,4200,6), (16,'Une si longue lettre',1979,3800,7),
 (17,'Les Soleils des indépendances',1968,5500,8), (18,'Allah n''est pas obligé',2000,8000,8),
 (19,'L''Autre Moitié du soleil',2008,14000,9), (20,'Americanah',2015,16500,9),
 (21,'L''Enfant noir',1953,2500,10), (22,'Petit Pays',2016,10500,11);

INSERT INTO adherent VALUES
 (1,'Ngo Bassa Amina','Douala'), (2,'Ekwalla Junior','Douala'), (3,'Fotso Brice','Bafoussam'),
 (4,'Mbarga Nadège','Yaoundé'), (5,'Tchinda Paul','Bafoussam'), (6,'Abena Carine','Douala'),
 (7,'Hamadou Ibrahim','Garoua'), (8,'Essomba Laure','Yaoundé'), (9,'Nkoulou Didier','Kribi'),
 (10,'Ndongo Grâce','Limbé');

INSERT INTO emprunt VALUES
 (1,1,1,'2025-09-14'), (2,9,2,'2025-10-02'), (3,14,3,'2025-11-20'), (4,4,5,'2025-12-05'),
 (5,22,1,'2026-01-08'), (6,11,4,'2026-01-19'), (7,13,3,'2026-02-03'), (8,20,6,'2026-02-27'),
 (9,6,5,'2026-03-15'), (10,12,2,'2026-04-02'), (11,16,7,'2026-05-11'), (12,3,3,'2026-06-23'),
 (13,18,8,'2026-09-30'), (14,10,6,'2026-10-14');
"""

# Ontologie (étape 2 d'ASPIRE). Le « genre » d'une propriété dit quel type de contrainte
# le générateur doit produire.
ONTOLOGY = {
    "concepts": {
        "Requête": {"parent": None, "abstrait": True},
        "Élément": {"parent": None, "abstrait": True},
        "Table": {"parent": "Élément", "proprietes": {"nom": {"genre": "reference", "vers": "schema.tables"}}},
        "Attribut": {"parent": "Élément", "proprietes": {
            "nom": {"genre": "reference", "vers": "schema.attributs"},
            "table": {"genre": "relation", "vers": "FROM", "sens": "appartient à une table du FROM"},
            "unicite": {"genre": "non-ambigu"}}},
        "Condition": {"parent": "Élément", "proprietes": {
            "forme": {"genre": "obligatoire", "parties": ["attribut", "opérateur", "valeur"]},
            "operateur": {"genre": "enumeration", "valeurs": ["=", "<>", "<", ">", "<=", ">="]},
            "valeur": {"genre": "type-compatible", "avec": "attribut"}}},
        "Tri": {"parent": "Élément", "proprietes": {
            "sens": {"genre": "enumeration", "valeurs": ["ASC", "DESC"]},
            "attribut": {"genre": "reference", "vers": "schema.attributs"},
            "table": {"genre": "relation", "vers": "FROM", "sens": "porte sur un attribut d'une table du FROM"}}},
        "Groupement": {"parent": "Élément", "proprietes": {
            "attribut": {"genre": "reference", "vers": "schema.attributs"},
            "table": {"genre": "relation", "vers": "FROM"},
            "dependance": {"genre": "dependance-groupement", "sens": "attributs du SELECT regroupés ou agrégés"}}},
        "CondGroupe": {"parent": "Condition", "proprietes": {
            "forme": {"genre": "groupement-requis"},
            "operateur": {"genre": "enumeration", "valeurs": ["=", "<>", "<", ">", "<=", ">="]},
            "contenu": {"genre": "agregat-ou-groupe"}}},
        "Agrégat": {"parent": "Attribut", "proprietes": {
            "fonction": {"genre": "enumeration", "valeurs": ["COUNT", "SUM", "AVG", "MIN", "MAX"]},
            "argument": {"genre": "type-numerique", "sens": "SUM et AVG sur des nombres"},
            "contexte": {"genre": "interdit-dans-where"}}},
        "Jointure": {"parent": "Condition", "proprietes": {
            "condition": {"genre": "obligatoire", "sens": "JOIN suivi de ON"},
            "tables": {"genre": "relation", "vers": "FROM", "sens": "relie la table jointe à une table déjà citée"}}},
        "SousRequête": {"parent": "Requête", "proprietes": {
            "colonnes": {"genre": "une-colonne", "sens": "une seule colonne avec IN ou une comparaison"}}},
    },
    # Structure de la solution (étape 3) : composant -> concept + cardinalité.
    # Les quatre premières lignes sont celles d'ASPIRE-Lite : les contraintes S01 à S12 gardent leurs numéros.
    "structure": [
        {"composant": "SELECT", "concept": "Attribut", "min": 1, "max": "n"},
        {"composant": "FROM", "concept": "Table", "min": 1, "max": "n"},
        {"composant": "WHERE", "concept": "Condition", "min": 0, "max": "n"},
        {"composant": "ORDER BY", "concept": "Tri", "min": 0, "max": "n"},
        {"composant": "GROUP BY", "concept": "Groupement", "min": 0, "max": "n"},
        {"composant": "HAVING", "concept": "CondGroupe", "min": 0, "max": "n"},
        {"composant": "SELECT", "concept": "Agrégat", "min": 0, "max": "n"},
        {"composant": "FROM", "concept": "Jointure", "min": 0, "max": "n"},
        {"composant": "WHERE", "concept": "SousRequête", "min": 0, "max": "n"},
    ],
}


def _sol(select, frm, where="", order="", group="", having=""):
    return {"select": select, "from": frm, "where": where, "group": group, "having": having, "order": order}


# Problèmes et solutions idéales (étape 5) : plusieurs solutions correctes possibles.
PROBLEMS = [
    {"id": 1, "niveau": 1, "titre": "Tous les titres",
     "texte": "Affichez le titre de tous les livres de la bibliothèque.",
     "solutions": [_sol("titre", "livre")]},
    {"id": 2, "niveau": 1, "titre": "Les livres chers",
     "texte": "Affichez le titre et le prix des livres qui coûtent plus de 10 000 FCFA.",
     "solutions": [_sol("titre, prix", "livre", "prix > 10000")]},
    {"id": 3, "niveau": 2, "titre": "Livres récents",
     "texte": "Affichez le titre et l'année des livres publiés à partir de l'an 2000, du plus ancien au plus récent.",
     "solutions": [_sol("titre, annee", "livre", "annee >= 2000", "annee ASC"),
                   _sol("titre, annee", "livre", "annee > 1999", "annee ASC")]},
    {"id": 4, "niveau": 2, "titre": "Adhérents de Douala",
     "texte": "Affichez le nom des adhérents qui habitent à Douala, classés par ordre alphabétique.",
     "solutions": [_sol("nom", "adherent", "ville = 'Douala'", "nom ASC")]},
    {"id": 5, "niveau": 3, "titre": "Livres et auteurs",
     "texte": "Affichez le titre de chaque livre avec le nom de son auteur.",
     "solutions": [_sol("titre, nom", "livre, auteur", "livre.id_auteur = auteur.id_auteur")]},
    {"id": 6, "niveau": 3, "titre": "Auteurs camerounais",
     "texte": "Affichez le titre des livres écrits par des auteurs du Cameroun.",
     "solutions": [_sol("titre", "livre, auteur", "livre.id_auteur = auteur.id_auteur AND pays = 'Cameroun'")]},
    {"id": 7, "niveau": 1, "titre": "Tous les auteurs",
     "texte": "Affichez le nom et le pays de tous les auteurs.",
     "solutions": [_sol("nom, pays", "auteur")]},
    {"id": 8, "niveau": 2, "titre": "Emprunts de l'année",
     "texte": "Affichez l'identifiant du livre et la date des emprunts faits depuis le 1er janvier 2026 "
              "(les dates s'écrivent '2026-01-01'), du plus récent au plus ancien.",
     "solutions": [_sol("id_livre, date_emprunt", "emprunt", "date_emprunt >= '2026-01-01'", "date_emprunt DESC"),
                   _sol("id_livre, date_emprunt", "emprunt", "date_emprunt > '2025-12-31'", "date_emprunt DESC")]},
    {"id": 9, "niveau": 3, "titre": "Livres de 1990 à 2010",
     "texte": "Affichez le titre et l'année des livres publiés entre 1990 et 2010 (inclus), du plus cher au moins cher.",
     "solutions": [_sol("titre, annee", "livre", "annee >= 1990 AND annee <= 2010", "prix DESC"),
                   _sol("titre, annee", "livre", "annee > 1989 AND annee < 2011", "prix DESC")]},
    {"id": 10, "niveau": 4, "titre": "Lecteurs de Bafoussam",
     "texte": "Affichez le titre des livres empruntés par des adhérents qui habitent à Bafoussam.",
     "solutions": [_sol("titre", "livre, emprunt, adherent",
                        "livre.id_livre = emprunt.id_livre AND emprunt.id_adherent = adherent.id_adherent AND ville = 'Bafoussam'")]},
    {"id": 11, "niveau": 3, "titre": "Auteurs de livres récents",
     "texte": "Affichez le nom de l'auteur et le titre des livres publiés après 2015, classés par nom d'auteur (ordre alphabétique).",
     "solutions": [_sol("nom, titre", "livre, auteur", "livre.id_auteur = auteur.id_auteur AND annee > 2015", "nom ASC"),
                   _sol("nom, titre", "livre, auteur", "livre.id_auteur = auteur.id_auteur AND annee >= 2016", "nom ASC")]},
    {"id": 12, "niveau": 2, "titre": "Livres à petit prix",
     "texte": "Affichez le titre et le prix des livres qui coûtent moins de 5 000 FCFA, du moins cher au plus cher.",
     "solutions": [_sol("titre, prix", "livre", "prix < 5000", "prix ASC")]},
    {"id": 13, "niveau": 2, "titre": "Pays des auteurs",
     "texte": "Affichez la liste des pays des auteurs, sans doublons.",
     "solutions": [_sol("DISTINCT pays", "auteur")]},
    {"id": 14, "niveau": 2, "titre": "Douala ou Yaoundé",
     "texte": "Affichez le nom des adhérents qui habitent à Douala ou à Yaoundé, par ordre alphabétique.",
     "solutions": [_sol("nom", "adherent", "ville IN ('Douala', 'Yaoundé')", "nom ASC"),
                   _sol("nom", "adherent", "ville = 'Douala' OR ville = 'Yaoundé'", "nom ASC")]},
    {"id": 15, "niveau": 2, "titre": "Titres en « Les »",
     "texte": "Affichez le titre des livres dont le titre commence par « Les ».",
     "solutions": [_sol("titre", "livre", "titre LIKE 'Les %'")]},
    {"id": 16, "niveau": 3, "titre": "Les livres de Léonora Miano",
     "texte": "Affichez le titre et l'année des livres de Léonora Miano, du plus récent au plus ancien.",
     "solutions": [_sol("titre, annee", "livre JOIN auteur ON livre.id_auteur = auteur.id_auteur", "nom = 'Léonora Miano'", "annee DESC"),
                   _sol("titre, annee", "livre, auteur", "livre.id_auteur = auteur.id_auteur AND nom = 'Léonora Miano'", "annee DESC")]},
    {"id": 17, "niveau": 3, "titre": "Nombre de livres",
     "texte": "Combien de livres la bibliothèque possède-t-elle ? Affichez seulement ce nombre.",
     "solutions": [_sol("COUNT(*)", "livre"), _sol("COUNT(id_livre)", "livre")]},
    {"id": 18, "niveau": 3, "titre": "Prix extrêmes et moyen",
     "texte": "Affichez le prix le plus bas, le prix le plus élevé et le prix moyen des livres.",
     "solutions": [_sol("MIN(prix), MAX(prix), AVG(prix)", "livre")]},
    {"id": 19, "niveau": 4, "titre": "Auteurs par pays",
     "texte": "Pour chaque pays, affichez le pays et le nombre d'auteurs, classés par pays (ordre alphabétique).",
     "solutions": [_sol("pays, COUNT(*)", "auteur", "", "pays ASC", "pays"),
                   _sol("pays, COUNT(id_auteur)", "auteur", "", "pays ASC", "pays")]},
    {"id": 20, "niveau": 4, "titre": "Prix moyen par auteur",
     "texte": "Pour chaque auteur, affichez son nom et le prix moyen de ses livres.",
     "solutions": [_sol("nom, AVG(prix)", "livre, auteur", "livre.id_auteur = auteur.id_auteur", "", "nom"),
                   _sol("nom, AVG(prix)", "livre JOIN auteur ON livre.id_auteur = auteur.id_auteur", "", "", "nom")]},
    {"id": 21, "niveau": 4, "titre": "Auteurs les plus présents",
     "texte": "Affichez le nom des auteurs qui ont au moins 3 livres dans la bibliothèque, avec leur nombre de livres.",
     "solutions": [_sol("nom, COUNT(*)", "livre JOIN auteur ON livre.id_auteur = auteur.id_auteur", "", "", "nom", "COUNT(*) >= 3"),
                   _sol("nom, COUNT(*)", "livre, auteur", "livre.id_auteur = auteur.id_auteur", "", "nom", "COUNT(*) > 2")]},
    {"id": 22, "niveau": 4, "titre": "Livres déjà empruntés",
     "texte": "Affichez le titre des livres qui ont été empruntés au moins une fois.",
     "solutions": [_sol("titre", "livre", "id_livre IN (SELECT id_livre FROM emprunt)"),
                   _sol("DISTINCT titre", "livre, emprunt", "livre.id_livre = emprunt.id_livre")]},
    {"id": 23, "niveau": 5, "titre": "Plus chers que la moyenne",
     "texte": "Affichez le titre et le prix des livres plus chers que le prix moyen des livres, du plus cher au moins cher.",
     "solutions": [_sol("titre, prix", "livre", "prix > (SELECT AVG(prix) FROM livre)", "prix DESC")]},
    {"id": 24, "niveau": 5, "titre": "Adhérents sans emprunt",
     "texte": "Affichez le nom des adhérents qui n'ont jamais emprunté de livre.",
     "solutions": [_sol("nom", "adherent", "id_adherent NOT IN (SELECT id_adherent FROM emprunt)"),
                   _sol("nom", "adherent", "NOT EXISTS (SELECT * FROM emprunt WHERE emprunt.id_adherent = adherent.id_adherent)")]},
    {"id": 25, "niveau": 3, "titre": "Le trio de tête",
     "texte": "Affichez le titre et le prix des 3 livres les plus chers.",
     "solutions": [_sol("titre, prix", "livre", "", "prix DESC LIMIT 3")]},
]

# Comptes créés au premier lancement (mots de passe à changer pour un vrai usage)
SEED_USERS = [
    ("prof", "Mme Ngono (enseignante)", "enseignant", "prof123"),
    ("auteur", "M. Kamga (auteur du tuteur)", "auteur", "auteur123"),
    ("etudiant", "Étudiant de démonstration", "etudiant", "etudiant123"),
]

# Élèves fictifs pour peupler l'espace enseignant : (identifiant, nom, [(problème, réponse), ...])
DEMO_STUDENTS = [
    ("amina", "Amina Ngo Bassa", [
        (1, _sol("titre", "livre")), (2, _sol("titre, prix", "livre", "prix > '10000'")), (2, _sol("titre, prix", "livre", "prix > 10000")),
        (4, _sol("nom", "adherent", "ville = Douala", "nom")), (4, _sol("nom", "adherent", "ville = 'Douala'", "nom")),
        (5, _sol("titre, nom", "livre, auteur")), (5, _sol("titre, nom", "livre, auteur", "livre.id_auteur = auteur.id_auteur")),
        (17, _sol("COUNT(*)", "livre")), (19, _sol("pays, COUNT(*)", "auteur", "", "pays")),
        (19, _sol("pays, COUNT(*)", "auteur", "", "pays", "pays")), (21, _sol("nom, COUNT(*)", "livre, auteur",
                                                                         "livre.id_auteur = auteur.id_auteur AND COUNT(*) >= 3", "", "nom")),
        (21, _sol("nom, COUNT(*)", "livre, auteur", "livre.id_auteur = auteur.id_auteur", "", "nom", "COUNT(*) >= 3"))]),
    ("junior", "Junior Ekwalla", [
        (1, _sol("*", "livre")), (1, _sol("titre", "livre")), (3, _sol("titre, annee", "livre", "annee >= 2000", "annee DESC")),
        (3, _sol("titre, annee", "livre", "annee >= 2000", "annee")), (6, _sol("titre", "livre, auteur", "pays = 'Cameroun'")),
        (6, _sol("titre", "livre, auteur", "id_auteur = id_auteur AND pays = 'Cameroun'")),
        (6, _sol("titre", "livre, auteur", "livre.id_auteur = id_auteur AND pays = 'Cameroun'")),
        (13, _sol("pays", "auteur")), (13, _sol("DISTINCT pays", "auteur"))]),
    ("brice", "Brice Fotso", [
        (7, _sol("nom, pays", "auteur")), (12, _sol("titre, prix", "livre", "prix <= 5000", "prix")), (12, _sol("titre, prix", "livre", "prix < 5000", "prix ASC")),
        (9, _sol("titre, annee", "livre", "annee BETWEEN 1990 AND 2010", "prix DESC")),
        (10, _sol("titre", "livre, emprunt, adherent", "livre.id_livre = emprunt.id_livre AND ville = 'Bafoussam'")),
        (10, _sol("titre", "livre, emprunt, adherent", "livre.id_livre = emprunt.id_livre AND emprunt.id_adherent = adherent.id_adherent AND ville = 'Bafoussam'")),
        (22, _sol("titre", "livre", "id_livre IN (SELECT id_livre FROM emprunt)")),
        (23, _sol("titre, prix", "livre", "prix > AVG(prix)", "prix DESC")), (23, _sol("titre, prix", "livre", "prix > (SELECT AVG(prix) FROM livre)", "prix DESC"))]),
    ("nadege", "Nadège Mbarga", [
        (1, _sol("titre", "livres")), (1, _sol("titre", "livre")), (2, _sol("titre", "livre", "prix > 10000")),
        (2, _sol("titre, prix", "livre", "prix >= 10000")), (2, _sol("titre, prix", "livre", "prix => 10000")),
        (8, _sol("id_livre, date_emprunt", "emprunt", "date_emprunt >= 2026-01-01", "date_emprunt DESC")),
        (8, _sol("id_livre, date_emprunt", "emprunt", "date_emprunt >= '2026-01-01'", "date_emprunt"))]),
    ("paul", "Paul Tchinda", [
        (1, _sol("titre", "livre")), (7, _sol("nom, pays", "auteur")), (14, _sol("nom", "adherent", "ville = 'Douala' AND ville = 'Yaoundé'", "nom")),
        (14, _sol("nom", "adherent", "ville IN ('Douala', 'Yaoundé')", "nom")), (15, _sol("titre", "livre", "titre LIKE 'Les%'")),
        (16, _sol("titre, annee", "livre JOIN auteur", "nom = 'Léonora Miano'", "annee DESC")),
        (16, _sol("titre, annee", "livre JOIN auteur ON livre.id_auteur = auteur.id_auteur", "nom = 'Léonora Miano'", "annee DESC"))]),
    ("carine", "Carine Abena", [
        (1, _sol("titre", "livre")), (2, _sol("titre, prix", "livre", "prix > 10000")), (3, _sol("titre, annee", "livre", "annee > 1999", "annee")),
        (12, _sol("titre, prix", "livre", "prix < 5000", "prix")), (17, _sol("COUNT(id_livre)", "livre")),
        (18, _sol("MIN(prix), MAX(prix), AVG(prix)", "livre")), (25, _sol("titre, prix", "livre", "", "prix DESC LIMIT 3")),
        (20, _sol("nom, AVG(prix)", "livre, auteur", "livre.id_auteur = auteur.id_auteur", "", "nom"))]),
]
