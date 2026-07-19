# app/prompt_manager.py

# This module defines prompt templates used by the SmartModuleGenerator.
# All prompts are intentionally generic and do not reference any specific
# subject matter, technologies, or domain examples. They operate on the
# provided course text to produce objectives, summaries, learning outcomes,
# session plans, evaluation tables, references, and consolidated syntheses.
# The templates rely on Bloom's taxonomy verbs and balanced coverage of all
# concepts present in the input documents.

import re
from typing import Dict, List

SPECIFIC_TERMS = [
    "Hadoop",
    "Spark",
    "MongoDB",
    "Hive",
    "Neo4j",
    "Big Data",
    "Machine Learning",
    "TensorFlow",
    "Scikit-learn",
    "Docker",
    "Kubernetes",
    "TCP/IP",
    "VLAN",
]


def validate_prompt_genericity(prompt: str) -> Dict[str, object]:
    """Vérifie si un prompt contient encore des termes trop spécifiques."""
    issues: List[str] = []
    lowered_prompt = prompt.lower()

    for term in SPECIFIC_TERMS:
        if term.lower() in lowered_prompt:
            issues.append(f"Terme trop spécifique détecté : {term}")

    return {
        "is_generic": not issues,
        "issues": issues,
    }


def module_objective_prompt(course_text: str) -> str:
    """Génère l'objectif général du module."""
    return f"""Tu es un expert en ingénierie pédagogique universitaire.

Le texte ci-dessous est une synthèse/résumé de plusieurs documents de formation.
Analyse ce texte pour produire un objectif de module global.

Ta mission : rédiger l'objectif général du module.

Consignes :
- Commence EXACTEMENT par : "À la fin de ce module, l'apprenant sera capable de..."
- Écris un seul paragraphe.
- Présente les compétences générales développées.
- Représente l'ensemble des thèmes abordés dans les supports de cours, de manière équilibrée, sans se concentrer sur un seul chapitre, une seule méthode ou un seul outil.
- Ne cite aucun titre de chapitre ni nom de document.
- Ne fais pas une liste.
- Utilise un style académique.
- Maximum 8 lignes.
- Répond uniquement par le texte de l'objectif, sans commentaire.

Synthèse du module :
-----------------------
{course_text}
-----------------------

Objectif du module :
"""


def document_summary_prompt(file_name: str, course_text: str) -> str:
    """Génère un résumé pédagogique clair pour un seul document de cours."""
    return f"""Tu es un expert en formation universitaire et en ingénierie pédagogique.

Le document suivant est un support de cours. Ton objectif est de produire un résumé pédagogique succinct et structuré.

Consignes :
- Indique le nom du document.
- Résume les thèmes principaux et les notions clés.
- Si le document contient des objectifs ou des notions pratiques, mentionne-les.
- Ne fournis pas de titre de chapitre interne ni de liste de sections.
- Répond en 4 à 6 phrases maximum.
- Répond uniquement par le texte du résumé.

Nom du document : {file_name}

Contenu du document :
-----------------------
{course_text}
-----------------------

Résumé pédagogique :
"""


def learning_outcomes_prompt(course_text: str) -> str:
    """Génère les acquis d'apprentissage selon la taxonomie de Bloom."""
    return f"""Tu es un expert en ingénierie pédagogique universitaire.

Le texte ci-dessous est une synthèse/résumé de plusieurs documents de cours.
Analyse ces informations et génère EXACTEMENT 8 acquis d'apprentissage (AA).

Ta mission : produire les acquis d'apprentissage du module au format strict suivant, sans aucune introduction, conclusion ou mise en forme Markdown supplémentaire.

Format OBLIGATOIRE (commence chaque ligne directement par AAx) :
AA1 : [verbe Bloom] [complément précis]
AA2 : [verbe Bloom] [complément précis]
AA3 : [verbe Bloom] [complément précis]
AA4 : [verbe Bloom] [complément précis]
AA5 : [verbe Bloom] [complément précis]
AA6 : [verbe Bloom] [complément précis]
AA7 : [verbe Bloom] [complément précis]
AA8 : [verbe Bloom] [complément précis]

Règles impératives :
- Commence DIRECTEMENT chaque ligne par "AA1 : ", "AA2 : ", etc.
- N'ajoute AUCUN caractère au début de la ligne (pas de tiret, pas de puce, pas d'étoile, pas de chiffre).
- N'écris pas de texte d'explication ou de salutations avant ou après.
- Chaque AA commence par UN SEUL verbe d'action Bloom.
- Utilise uniquement des verbes de Bloom de la liste autorisée ci-dessous.
- N'utilise PAS de sous-listes ou de commentaires.
- Chaque acquis doit être spécifique au contenu du module étudié.
- Les acquis doivent être déduits uniquement des supports de cours fournis.
- N'invente pas de notions absentes du cours.
- Représente l'ensemble des thèmes abordés dans le module, sans privilégier un seul chapitre, une seule technologie ou une seule méthode.
- Évite une distribution artificielle de tous les acquis au même niveau de Bloom ; varie les niveaux de manière cohérente en fonction du contenu.
- Évite de produire huit acquis tous au même niveau ; mélange les niveaux de Bloom selon la complexité réelle des notions présentes.

Verbes Bloom autorisés :
- Niveau 1 (Mémoriser) : définir, identifier, nommer, citer, rappeler, énumérer, reconnaître
- Niveau 2 (Comprendre) : expliquer, décrire, résumer, interpréter, illustrer, classer, comparer
- Niveau 3 (Appliquer) : appliquer, utiliser, exécuter, implémenter, calculer, démontrer, manipuler
- Niveau 4 (Analyser) : analyser, différencier, examiner, organiser, contraster, décomposer
- Niveau 5 (Évaluer) : évaluer, justifier, critiquer, argumenter, valider, juger
- Niveau 6 (Créer) : concevoir, créer, développer, planifier, élaborer, produire, proposer

Résumé du module :
-----------------------
{course_text}
-----------------------

Acquis d'apprentissage :
"""


def chapters_prompt(course_text: str) -> str:
    """Extrait le contenu détaillé par séance avec objectifs Bloom, durée et rendu."""
    return f"""Tu es un expert en ingénierie pédagogique universitaire.

Le texte ci-dessous est une synthèse/résumé de plusieurs documents de cours.
Ton objectif est de produire un plan de séances/chapitres structuré pour la formation.

Tu dois générer de réelles séances d'apprentissage, pas un simple résumé de document.

Format EXACT requis pour chaque séance (respecte scrupuleusement les balises) :

SEANCE: [numéro de séance, ex: 1, 2, 3]
CHAPITRE: [Titre du chapitre ou de la séance]
OBJECTIFS:
- [Verbe Bloom de la liste] [objectif précis]
- [Verbe Bloom de la liste] [objectif précis]
SITUATION: [Cours intégré / TP / Workshop / PowerPoint / Autre]
DUREE: [ex: 1h30min / 3h / 1h30]
RENDU: [Homework / TP / Workshop / (laisser vide si aucun)]
---

Règles importantes :
- Chaque objectif commence OBLIGATOIREMENT par un verbe d'action de Bloom.
- Génère entre 5 et 10 séances au total couvrant l'ensemble des concepts du module.
- Représente l'ensemble des notions essentielles présentes dans les supports, de manière équilibrée, sans te limiter à un seul chapitre, une seule technologie ou une seule partie du cours.
- Répond uniquement avec les séances formatées, sans texte explicatif, introduction ou mise en forme Markdown supplémentaire.
- Ne saute jamais la balise "---" entre les séances.

Synthèse du module :
-----------------------
{course_text}
-----------------------

Contenu détaillé :
"""


def evaluation_table_prompt(learning_outcomes: str) -> str:
    """Génère le tableau croisé compétences × modes d'évaluation."""
    return f"""Tu es un expert en ingénierie pédagogique universitaire.

Voici les acquis d'apprentissage du module :
{learning_outcomes}

Ta mission : Générer le tableau d'évaluation qui associe chaque compétence à ses modes d'évaluation.

Modes d'évaluation disponibles :
- Oral assessment
- Written exam/MCQ
- Report/Homework
- Presentation
- TP
- Project

Format EXACT pour chaque entrée (respecte les balises) :
COMPETENCE: [description courte de la compétence]
EVALUATION: [mode1, mode2]
---

Règles d'attribution :
- Niveau 1-2 (Mémoriser, Comprendre) → Written exam/MCQ
- Niveau 3 (Appliquer) → TP
- Niveau 4 (Analyser) → Report/Homework ou Project
- Niveau 5 (Évaluer) → Oral assessment ou Report/Homework
- Niveau 6 (Créer) → Project ou Presentation
- Les compétences pratiques (manipuler, implémenter) → toujours TP
- Maximum 3 modes par compétence.

Tableau d'évaluation :
"""


def references_prompt(course_text: str) -> str:
    """Extrait les références bibliographiques du cours ou en suggère."""
    return f"""Tu es un expert en ingénierie pédagogique universitaire.

Analyse la synthèse/résumé de cours ci-dessous et extrait toutes les références bibliographiques mentionnées (sites web, livres, documentations, plateformes).

Si la synthèse ne contient pas de références explicites, propose des références clés, officielles et reconnues sur les thèmes réellement présents dans le module.

Priorité de sélection :
1. Documentation officielle
2. Livres de référence
3. Articles scientifiques
4. Normes ou standards officiels si pertinents

Si plusieurs thèmes ou domaines sont présents, choisis des références adaptées à l'ensemble du contenu, sans te limiter à un seul sujet.

Réponds uniquement par des lignes commençant par :
REFERENCE: [référence complète]

Génère au minimum 3 références.

Synthèse de cours :
-----------------------
{course_text}
-----------------------

Références bibliographiques :
"""


def module_consolidation_prompt(course_summaries: str) -> str:
    """Génère une synthèse consolidée globale à partir des résumés individuels."""
    return f"""Tu es un expert en ingénierie pédagogique et en formation universitaire.

Ci-dessous se trouvent les résumés individuels de tous les supports de cours fournis pour un module d'enseignement.
Certains résumés concernent des chapitres ou des technologies différentes.

Ta mission : Rédiger une synthèse pédagogique consolidée globale équilibrée de l'ensemble de ces documents.
Cette synthèse doit représenter l'ensemble du module et intégrer de manière équilibrée tous les concepts, méthodes, outils ou notions présents dans les différents supports, sans se focaliser sur un seul chapitre, un seul domaine ou une seule technologie.

Consignes :
- Structure la synthèse de manière à faire ressortir la progression logique du module.
- Rédige un texte clair et fluide de 400 à 600 mots maximum.
- Si plusieurs technologies, méthodes, outils ou concepts sont présents, chacun doit être représenté de manière équilibrée.
- Ne te concentre jamais sur un seul chapitre ou une seule technologie.
- Réponds uniquement avec le texte de la synthèse consolidée, sans introduction ni conclusion de politesse.

Résumés individuels des supports :
-----------------------
{course_summaries}
-----------------------

Synthèse consolidée :
"""