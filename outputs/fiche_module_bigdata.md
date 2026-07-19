# Module : Advanced BigData

**Dernière mise à jour :** Septembre 2025

| Code      | HE  | HNE | ECTS |
| ---       | --- | --- | ---  |
| INFABD-01 | 42h |     |      |

**Responsable Module :** Rim Bouhaouel (<rim.bouhaouel@esprit.tn>)

**Enseignants – Intervenants :** Rim Bouhaouel, Manel Khamessi, Nesrine Bouazizi, Mariem Glaa, Lilia Gossa, Noura Abddaoui, Med Amine Bouzouita, Jihene Jebri, Marouan Raddaoui

**Unité pédagogique :** GL-BD

**Unité d'enseignement :** Informatique Décisionnelle

**Prérequis :** Base de données, Python, Java

**Niveaux et Options :** 4ème ERP-BI, 4ème DS, 4ème SAE, 4ème TWIN

---

## Objectif du module

L'objectif de ce module est d'enseigner les opérations CRUD (Create, Read, Update, Delete) dans le cadre de la base de données MongoDB. Il traite des éléments suivants:

- Utilisation du Mongo Shell pour interroger et administrer la base de données;
- Types de données acceptés par MongoDB;
- Insertion, lecture, mise à jour et suppression de documents;
- Transfert de données entre la base de données et des fichiers ou autres sources;
- Importation/Exportation et sauvegarde/récupération des données.

Il est important de noter que MongoDB ne nécessite pas un schéma strict, ce qui permet une grande flexibilité dans l'ajout et la modification de documents avec différentes structures. De plus, il permet l'utilisation d'opérateurs pour filtrer les données.

---

## Mode d'évaluation

La moyenne de ce module est calculée comme suit :

> **Moyenne (INFABD-01) = contrôle continu × 40% + Examen × 60%**

La note du contrôle continu est la moyenne des travaux pratiques présentiels et les travaux individuels non présentiels (Homework) et les workshops pratiques à la fin de chaque période.

---

## Acquis d'apprentissage

À la validation de ce module l'étudiant sera capable de :

| Code | Acquis d'apprentissage | Niveau d'approfondissement (*) |
| ---  | ---                    | ---                            |

*\* (1 : Mémoriser, 2 : Comprendre, 3 : Appliquer, 4 : Analyser, 5 : Évaluer, 6 : Créer)*

---

## Contenu détaillé

*Note : format des chapitres non reconnu — sortie brute LLM ci-dessous.*

```text
This document appears to be a study guide or tutorial on MongoDB CRUD (Create, Read, Update, Delete) operations using the Mongo Shell. Here's a summary of the main points:

1. Mongo Shell: The best way to interact with MongoDB is by using the shell. All administration tasks are done through the shell. The MongoDB shell is simple to use.

2. Starting and connecting to the Mongo Shell: Open cmd and type `mongod` to start the MongoDB server, then `mongo` to connect to it. To stop the server, use the command `db.shutdownServer()`.

3. Bases de données et collections: By default, the MongoDB server points to the database named 'test' upon each new connection. To change the current database, use the command `use <name>`, for example: `use mabd`. To list all databases, use `show dbs`. To see all collections in a database, use `show collections`. To drop a database, use `db.runCommand({dropDatabase: 1})`.

4. Types de données: MongoDB supports different data types like Int/double, boolean, String, Array, Date, Object, etc. For example, an integer would be represented as `{a:1}`, a boolean as `{b:true}`, and a string as `{c:'hello'}`.

5. CRUD operations in MongoDB have the following syntax: `db.<collection>.<method>`. For instance, to insert a document into a collection called people, you would use: `db.people.insert({name: "Olivier", etude : "Master"})`.

6. Insertion: To insert a document, use the command `db.collection.insert( <document> )`. MongoDB automatically assigns an ObjectId to each document as its unique identifier if not specified during insertion. This identifier cannot be modified and serves as the primary key of the collection.

7. Lecture: Use the `find()` command to search for documents. `find()` can take two parameters: the first is a document that defines the search criteria, and the second is a document that restricts the returned fields. By default, all fields are returned. You can also specify options like `_id:0` or `_id:false` to exclude the identifier from the results.

8. Lecture: Use the `findOne()` command to return at most one document. Without arguments, it returns a random document from the collection.

9. Utilisation d'opérateurs: MongoDB provides various operators to filter documents more effectively. Examples include $gt (greater than), $gte (greater than or equal to), $lt (less than), $lte (less than or equal to), $exists, $type, $regex, $or, and $and.

10. SQL equivalents: The MongoDB commands are equivalent to SQL commands in some cases. For example, `db.people.find()` is similar to `Select * from people`.

11. Pagination and formatting: In the Mongo Shell, results are paginated, and you can navigate through them using the command `it`. To format the output nicely, add the `pretty()` function at the end of the find() or findOne() command. For example, `db.emp.find().pretty()`.
```

---

## Évaluation

| Compétence                                                                                                                                                   | Oral assessment | Written exam/MCQ | Report/Homework | Presentation | TP  | Project |
| ---                                                                                                                                                          | ---             | ---              | ---             | ---          | --- | ---     |
| Utilisation de MongoDB Shell et les opérations CRUD (Create, Read, Update, Delete)                                                                           |                 |                  |                 |              | X   |         |
| Comprendre les types de données pris en charge par MongoDB                                                                                                   |                 | X                |                 |              |     |         |
| Utiliser la commande CRUD pour exécuter des opérations Create, Read, Update, Delete sur une collection donnée                                                |                 |                  |                 |              | X   |         |
| Spécifier un document comme critère de recherche avec la commande find() et restreindre les champs du document retourné                                      |                 |                  | X               |              |     |         |
| Utiliser des opérateurs tels que $gt, $gte, $lt, $lte, $exists, $type, $regex, $or et $and pour spécifier les critères de recherche de manière plus flexible |                 |                  | X               |              |     |         |
| Utiliser la commande findOne() pour retourner au plus un document de la collection donnée                                                                    |                 |                  |                 |              | X   |         |
| Manipuler et implémenter l'utilisation des différents types de données dans MongoDB                                                                          |                 |                  |                 |              | X   |         |
| Évaluer les performances de MongoDB Shell en utilisant les commandes CRUD et les opérateurs spécifiques pour optimiser le temps d'exécution des requêtes     | X               |                  | X               |              |     |         |

---

## Références

*Aucune référence détectée.*
