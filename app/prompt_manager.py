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

Le texte ci-dessous est une synthèse de plusieurs documents de formation.
Analyse ce texte pour produire l'OBJECTIF GLOBAL et unifié du module (fiche module), sans devenir un résumé des chapitres ni du cours.

Ta mission : rédiger l'objectif général du module.

Consignes :
- Commence EXACTEMENT par : "À la fin de ce module, l'apprenant sera capable de..."
- Écris un seul paragraphe.
- Formule des compétences globales transférables. L'objectif doit être réellement global et holistique, et ne doit absolument pas être une juxtaposition ou un résumé des chapitres.
- Ne reprends pas les détails, exemples, sous-cas ou outils ; ceux-ci appartiennent au contenu détaillé.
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

Le texte ci-dessous est une synthèse de plusieurs documents de cours.
Analyse ces informations et génère EXACTEMENT 8 acquis d'apprentissage (AA) pour une FICHE MODULE.

Ta mission : produire des acquis d'apprentissage orientés COMPÉTENCE, au format strict suivant, sans aucune introduction, conclusion ou mise en forme Markdown supplémentaire.

Format OBLIGATOIRE (commence chaque ligne directement par AAx) :
AA1 : [verbe Bloom] [objet d'apprentissage clair]
AA2 : [verbe Bloom] [objet d'apprentissage clair]
AA3 : [verbe Bloom] [objet d'apprentissage clair]
AA4 : [verbe Bloom] [objet d'apprentissage clair]
AA5 : [verbe Bloom] [objet d'apprentissage clair]
AA6 : [verbe Bloom] [objet d'apprentissage clair]
AA7 : [verbe Bloom] [objet d'apprentissage clair]
AA8 : [verbe Bloom] [objet d'apprentissage clair]

Règles impératives :
- Commence DIRECTEMENT chaque ligne par "AA1 : ", "AA2 : ", etc.
- N'ajoute AUCUN caractère au début de la ligne (pas de tiret, pas de puce, pas d'étoile, pas de chiffre).
- N'écris pas de texte d'explication ou de salutations avant ou après.
- Chaque AA = UNE SEULE phrase TRÈS courte (maximum 15 mots).
- Chaque AA commence par UN SEUL verbe d'action Bloom, suivi d'un objet d'apprentissage clair axé sur la compétence.
- Chaque AA exprime une COMPÉTENCE observable, pas un résumé du contenu du cours.
- INTERDICTION FORMELLE de reprendre des listes d'exemples, d'outils ou de détails techniques dans les AA. Pas de liste de technologies, pas de liste d'articles de loi, etc.
- Les détails techniques appartiennent au contenu détaillé des chapitres, pas aux AA.
- Utilise uniquement des verbes de Bloom de la liste autorisée ci-dessous.
- N'utilise PAS de sous-listes ou de commentaires.
- Les acquis doivent être déduits uniquement des supports de cours fournis.
- N'invente pas de notions absentes du cours.
- Représente l'ensemble des thèmes abordés dans le module, sans privilégier un seul chapitre, une seule technologie ou une seule méthode.
- Varie les niveaux de Bloom de manière cohérente avec la complexité des compétences visées.
- Évite de produire huit acquis tous au même niveau ; mélange les niveaux de Bloom selon la complexité réelle des compétences.
- Le verbe choisi doit correspondre réellement au niveau visé (ex. "interpréter" = niveau 4, "analyser" = niveau 4, "évaluer" = niveau 5).

Verbes Bloom autorisés :
- Niveau 1 (Mémoriser) : définir, identifier, nommer, citer, rappeler, énumérer, reconnaître
- Niveau 2 (Comprendre) : expliquer, décrire, résumer, illustrer, classer, comparer, distinguer
- Niveau 3 (Appliquer) : appliquer, utiliser, exécuter, implémenter, calculer, démontrer, manipuler
- Niveau 4 (Analyser) : analyser, différencier, examiner, organiser, contraster, décomposer, interpréter
- Niveau 5 (Évaluer) : évaluer, justifier, critiquer, argumenter, valider, juger
- Niveau 6 (Créer) : concevoir, créer, développer, planifier, élaborer, produire, proposer

Exemples de formulation attendue :
- AA1 : Définir les concepts fondamentaux du domaine étudié.
- AA4 : Analyser une situation professionnelle complexe du secteur concerné.
- AA5 : Évaluer la pertinence d'une démarche proposée dans un cas donné.

Exemples à éviter :
- AA4 : Interpréter l'article 12, l'article 15, la loi X, le décret Y et les exceptions... (contient une liste d'exemples/détails)
- AA2 : Comprendre tout le chapitre 3 sur... (résumé de contenu, pas une compétence)

Résumé du module :
-----------------------
{course_text}
-----------------------

Acquis d'apprentissage :
"""


def chapters_prompt(course_text: str, num_chapters: int = None, chapter_titles: List[str] = None) -> str:
    """Extrait le contenu détaillé par séance avec objectifs Bloom, durée et rendu."""
    if num_chapters and num_chapters > 0:
        seance_rule = f"- Génère EXACTEMENT {num_chapters} séance(s) au total (numérotées de 1 à {num_chapters}). Tu dois créer exactement 1 séance par chapitre/support fourni, dans l'ordre de 1 à {num_chapters}."
    else:
        seance_rule = "- Génère exactement le nombre de séances correspondant au nombre de chapitres fournis."

    titles_rule = ""
    if chapter_titles:
        formatted_titles = "\n".join([f"  Séance {i+1} -> CHAPITRE: {title}" for i, title in enumerate(chapter_titles)])
        titles_rule = f"\nTitres OBLIGATOIRES des chapitres (à réutiliser EXACTEMENT sans aucune modification pour la balise CHAPITRE:) :\n{formatted_titles}\n"

    return f"""Tu es un expert en ingénierie pédagogique universitaire.

Le texte ci-dessous est une synthèse de plusieurs documents de cours.
Ton objectif est de produire le CONTENU DÉTAILLÉ d'une fiche module (séances/chapitres), pas un résumé global du cours.

Règle ABSOLUE : tu ne peux utiliser QUE les informations présentes dans les documents sources.
- N'invente JAMAIS une durée, un rendu ou une situation d'apprentissage absent du document.
- Si une information est absente du document source, laisse le champ VIDE ou écris "Non spécifié".
- N'ajoute JAMAIS de connaissances externes ou de valeurs par défaut inventees.

Tu dois générer de réelles séances d'apprentissage structurées pour la formation.

Format EXACT requis pour chaque séance (respecte scrupuleusement les balises) :

SEANCE: [numéro de séance, ex: 1, 2, 3]
CHAPITRE: [Titre exact d'origine du chapitre ou du support]
OBJECTIFS:
- [Verbe Bloom de la liste] [objectif pédagogique court et global]
- [Verbe Bloom de la liste] [objectif pédagogique court et global]
CONTENU:
- [Notion ou point technique réellement présent dans le support]
- [Notion ou point technique réellement présent dans le support]
SITUATION: [Cours intégré / TP / Workshop — ou laisser vide si absent du document]
DUREE: [Uniquement si mentionnée dans le document source, sinon laisser vide]
RENDU: [Uniquement si mentionné dans le document source, sinon laisser vide]
---
{titles_rule}
Règles importantes :
- OBJECTIFS : compétences pédagogiques globales de la séance (2 à 3 objectifs maximum, phrases courtes).
- CONTENU : détails techniques, notions, méthodes, exemples ou points de cours réellement présents dans le support correspondant.
- Ne mets pas dans OBJECTIFS ce qui relève du CONTENU détaillé (articles, outils, étapes techniques, listes d'exemples).
- Chaque objectif commence OBLIGATOIREMENT par un verbe d'action de Bloom.
{seance_rule}
- Pour le champ CHAPITRE:, conserve IMPÉRATIVEMENT le titre d'origine exact sans le modifier, le paraphraser ou l'inventer.
- Ne rajoute AUCUN crochet ou traduction de catégorie (ex: [Analyse], [Évaluation], [Niveau 4]) à côté des verbes d'action.
- SITUATION : Choisis parmi [Cours intégré / TP / Workshop / Autre]. NE METS JAMAIS le type ou nom d'un fichier (ex: 'PowerPoint', 'PPT', 'PDF', 'Fichier') ; utilise 'Cours intégré' à la place.
- DUREE : NE jamais inventer une durée. Si la durée n'est pas explicitement indiquée dans le support, écris exactement : Non spécifiée
- RENDU : NE jamais inventer un rendu. Si le rendu n'est pas explicitement indiqué dans le support, laisse le champ vide.
- Représente l'ensemble des notions essentielles présentes dans les supports, de manière équilibrée.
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

Voici les acquis d'apprentissage du module (formulations orientées compétence) :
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
COMPETENCE: [reformulation courte de la compétence visée]
EVALUATION: [mode1, mode2]
---

Règles d'attribution :
- Reprends chaque AA comme une compétence évaluable, sans copier une liste de contenu du cours.
- Niveau 1-2 (Mémoriser, Comprendre) → Written exam/MCQ
- Niveau 3 (Appliquer) → TP
- Niveau 4 (Analyser, Interpréter) → Report/Homework ou Project
- Niveau 5 (Évaluer) → Oral assessment ou Report/Homework
- Niveau 6 (Créer) → Project ou Presentation
- Les compétences pratiques (manipuler, implémenter) → toujours TP
- Maximum 3 modes par compétence.

Tableau d'évaluation :
"""


def references_prompt(course_text: str) -> str:
    """Extrait les références bibliographiques du cours ou en propose de pertinentes."""
    return f"""Tu es un expert en ingénierie pédagogique universitaire.

Analyse la synthèse/résumé de cours ci-dessous et extrait les références bibliographiques (sites web, livres, documentations, plateformes) qui y sont EXPLICITEMENT mentionnées.

Règles impératives :
- Cherche d'abord les références explicitement présentes dans le texte de cours.
- Si le texte de cours ne contient AUCUNE référence bibliographique explicite, tu DOIS OBLIGATOIREMENT proposer entre 3 et 5 références bibliographiques PERTINENTES et RÉALISTES en rapport avec le sujet du cours. Ces références doivent être des ouvrages, articles ou ressources académiques reconnus et crédibles dans le domaine traité.
- Dans tous les cas, tu DOIS fournir des références. Ne réponds JAMAIS par "Aucune référence" ou toute phrase similaire.
- Réponds uniquement par des lignes commençant par :
REFERENCE: [Titre ou Nom du support - Auteur/Éditeur (Année ou Lien URL)]
- Génère entre 3 et 5 références au total.
- Chaque référence doit inclure un titre, un auteur ou éditeur, et une année de publication entre parenthèses, par exemple : (2020).
- Chaque référence doit être courte, claire et tenir sur une seule ligne concise (max 15 mots par référence).
- N'ajoute pas de descriptions longues, de résumés ou de paragraphes explicatifs.
- N'écris aucune phrase d'introduction ou de conclusion.

Synthèse de cours :
-----------------------
{course_text}
-----------------------

Références bibliographiques :
"""


def extract_chapter_title_prompt(file_name: str, content_sample: str) -> str:
    """Demande à l'LLM d'extraire le titre pédagogique d'un chapitre à partir de son contenu."""
    return f"""Tu es un expert en ingénierie pédagogique.
Analyse le début du document de cours ci-dessous pour en extraire le VRAI TITRE PÉDAGOGIQUE du chapitre ou de la séance.

Consignes :
- Retourne uniquement le titre propre, sans préfixe comme "Chapitre 1 :", "Titre :", "Title:", ni guillemets.
- Ne fais aucune phrase d'introduction ou de conclusion.
- Si aucun titre pédagogique clair n'est présent dans le texte, retourne le nom de fichier nettoyé : {file_name.split('.')[0].replace('_', ' ').replace('-', ' ')}
- Maximum 10 mots.

Texte du document (début) :
{content_sample[:2000]}

Titre pédagogique :"""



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