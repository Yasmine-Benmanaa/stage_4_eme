# Advanced BigData
**Dernière mise à jour :** Septembre 2025

| Code | HE | HNE | ECTS |
|---|---|---|---|
| INFABD-01 | 42h |  |  |

**Responsable Module :** Rim Bouhaouel (rim.bouhaouel@esprit.tn)

**Enseignants – Intervenants :** Rim Bouhaouel, Manel Khamessi, Nesrine Bouazizi, Mariem Glaa, Lilia Gossa, Noura Abddaoui, Med Amine Bouzouita, Jihene Jebri, Marouan Raddaoui

**Unité pédagogique :** GL-BD

**Unité d'enseignement :** Informatique Décisionnelle

**Prérequis :** Base de données, Python, Java

**Niveaux et Options :** 4ème ERP-BI, 4ème DS, 4ème SAE, 4ème TWIN

---

## Objectif du module

À la fin de ce module, l'apprenant sera capable de concevoir et mettre en œuvre efficacement des solutions big data, intégrant divers outils et technologies open-source comme Hadoop, MongoDB, Hive, Neo4j, ainsi que leurs écosystèmes respectifs, pour gérer et analyser des ensembles de données complexes et volumineux.

---

## Mode d'évaluation

La moyenne de ce module est calculée comme suit :

> **Moyenne (INFABD-01) = contrôle continu × 40% + Examen × 60%**

La note du contrôle continu est la moyenne des travaux pratiques présentiels et les travaux individuels non présentiels (Homework) et les workshops pratiques à la fin de chaque période.

---

## Acquis d'apprentissage

À la validation de ce module l'étudiant sera capable de :

| Code | Acquis d'apprentissage | Niveau d'approfondissement (*) |
|---|---|---|
| AA1 | Identifier les concepts fondamentaux du big data. | 1 |
| AA2 | Expliquer l'écosystème Hadoop et ses principales composantes. | 2 |
| AA3 | Utiliser Hue pour gérer un environnement Hadoop. | 3 |
| AA4 | Analyser les performances d'un pipeline Hive. | 4 |
| AA5 | Évaluer la pertinence de l'utilisation d'HDFS dans une situation donnée. | 5 |
| AA6 | Concevoir des index avancés en MongoDB pour optimiser les requêtes. | 6 |
| AA7 | Distinguer les caractéristiques des bases de données NoSQL et RDBMS. | 2 |
| AA8 | Proposer une stratégie de gestion de données complexes avec Neo4j. | 6 |

*\* (1 : Mémoriser, 2 : Comprendre, 3 : Appliquer, 4 : Analyser, 5 : Évaluer, 6 : Créer)*

---

## Contenu détaillé

### Séance 1 – Chapitre 1 : Écosystème Hadoop

  - Analyser l'écosystème Hadoop
  - Identifier les outils clés du système Hadoop

**Contenu détaillé :**
  - Introduction au framework Hadoop
  - Définition de l'écosystème Hadoop et ses composants principaux (HDFS, MapReduce, YARN)
  - Description des outils simplifiants le travail avec Hadoop : Hue, Pig, Hive, Mahout, Flume, Sqoop

| **Situation(s) d'apprentissage** | Cours intégré |
|---|---|
| **Durée** | Non spécifiée |
| **Rendu(s)** | Non spécifié |

### Séance 2 – Chapitre 2 : Opérations CRUD

  - Exécuter des opérations de création (Create), lecture (Read) et mise à jour (Update)
  - Effectuer la suppression (Delete) d'éléments dans une base de données NoSQL

**Contenu détaillé :**
  - Définition des opérations CRUD
  - Exemples pratiques de création, de lecture, de mise à jour et de suppression de documents en utilisant MongoDB

| **Situation(s) d'apprentissage** | TP |
|---|---|
| **Durée** | Non spécifiée |
| **Rendu(s)** | Code source de scripts d'insertion, de recherche, de mise à jour et de suppression |

### Séance 3 – Chapitre 3 : Introduction à HDFS

  - Comprendre l’architecture du HDFS
  - Expliquer le rôle des NameNode et DataNodes dans le système

**Contenu détaillé :**
  - Présentation du HDFS (Hadoop Distributed File System)
  - Explication de la réplication des données pour garantir l'intégrité
  - Rôles respectifs des NameNode et des DataNodes

| **Situation(s) d'apprentissage** | Cours intégré |
|---|---|
| **Durée** | Non spécifiée |
| **Rendu(s)** | Diagramme conceptuel du HDFS |

### Séance 4 – Chapitre 4 : Opérations d’agrégation

  - Appliquer les méthodes de manipulation et transformation des données en MongoDB
  - Utiliser le langage de requête pour optimiser l'agrégation des données

**Contenu détaillé :**
  - Introduction aux pipelines d'agrégation en MongoDB
  - Exemples d'utilisation de méthodes aggrégatives : `$match`, `$project`, `$group`, `$unwind`

| **Situation(s) d'apprentissage** | TP |
|---|---|
| **Durée** | Non spécifiée |
| **Rendu(s)** | Script de pipeline aggrégation |

### Séance 5 – Chapitre 5 : Langages de requête Hive

  - Utiliser le langage Hive pour écrire des scripts MapReduce simplifiés
  - Comprendre la création et gestion de bases de données et tables

**Contenu détaillé :**
  - Présentation du langage HiveQL (Hive Query Language)
  - Exemples d'utilisation de partitions pour optimiser les performances

| **Situation(s) d'apprentissage** | Cours intégré |
|---|---|
| **Durée** | Non spécifiée |
| **Rendu(s)** | Scripts HiveQL |

### Séance 6 – Chapitre 6 : Création et affichage d’un index

  - Comprendre l'importance de l’indexation dans MongoDB
  - Expliquer les différents types d'index (composé, unique, sparse)

**Contenu détaillé :**
  - Définition des indices en MongoDB
  - Exemples pratiques de création d’indices composés et uniques

| **Situation(s) d'apprentissage** | TP |
|---|---|
| **Durée** | Non spécifiée |
| **Rendu(s)** | Code source pour la création et l'affichage d'indices |

### Séance 7 – Chapitre 6 : Neo4j

  - Modéliser des schémas graphiques dans Neo4j
  - Utiliser la syntaxe Cypher pour manipuler les données

**Contenu détaillé :**
  - Introduction à Neo4j, une base de données orientée graphe
  - Exemples de modélisation de relations entre nœuds et arêtes

| **Situation(s) d'apprentissage** | Workshop |
|---|---|
| **Durée** | Non spécifiée |
| **Rendu(s)** | Modèles graphiques créés |

### Séance 8 – Chapitre 8 : Introduction

  - Comprendre l’importance des technologies Big Data dans le traitement d’ensembles de données volumineux et diversifiés

**Contenu détaillé :**
  - Définitions du big data : volume, variété, vélocité

| **Situation(s) d'apprentissage** | Cours intégré |
|---|---|
| **Durée** | Non spécifiée |
| **Rendu(s)** | Non spécifié |

### Séance 9 – Chapitre 9 : Introduct

  - Comprendre les bases de l’architecture Hadoop et son écosystème

**Contenu détaillé :**
  - Reprises des concepts fondamentaux abordés dans la séance 1

| **Situation(s) d'apprentissage** | Cours intégré |
|---|---|
| **Durée** | Non spécifiée |
| **Rendu(s)** | Non spécifié |

### Séance 10 – Chapitre 10 : Introduction à la Base de Données Orientée Documents MongoDB

  - Comprendre les principes de base d'une base de données orientée documents
  - Identifier les avantages et les applications pratiques des bases de données NoSQL

**Contenu détaillé :**
  - Introduction aux bases de données orientées documents
  - Comparaison avec des bases de données relationnelles traditionnelles

| **Situation(s) d'apprentissage** | Cours intégré |
|---|---|
| **Durée** | Non spécifiée |
| **Rendu(s)** | Non spécifié |

---

## Évaluation

| Compétence | Oral assessment | Written exam/MCQ | Report/Homework | Presentation | TP | Project |
|---|---|---|---|---|---|---|
| Identifier les concepts fondamentaux du big data. |  | X |  |  |  |  |
| Expliquer l'écosystème Hadoop et ses principales composantes. |  |  |  | X | X |  |
| Utiliser Hue pour gérer un environnement Hadoop. |  |  |  |  | X |  |
| Analyser les performances d'un pipeline Hive. |  |  | X |  |  | X |
| Évaluer la pertinence de l'utilisation d'HDFS dans une situation donnée. | X |  | X |  |  |  |
| Concevoir des index avancés en MongoDB pour optimiser les requêtes. |  |  |  | X |  | X |
| Distinguer les caractéristiques des bases de données NoSQL et RDBMS. |  | X |  |  |  |  |
| Proposer une stratégie de gestion de données complexes avec Neo4j. |  |  |  |  |  | X |

---

## Références

Aucune référence bibliographique explicitement mentionnée
