# app/output_formatter.py
"""
Parseurs et formateurs pour la fiche module pédagogique.

Ce module :
  1. Parse les sorties brutes du LLM (chapitres, tableau évaluation, références)
  2. Formate chaque section en Markdown structuré
  3. Assemble la fiche module complète selon le modèle institutionnel ESPRIT
"""

import re
from typing import Dict, List


# ═══════════════════════════════════════════════════════════════════════════════
# PARSEURS — convertissent les sorties LLM brutes en structures Python
# ═══════════════════════════════════════════════════════════════════════════════

def clean_objective(obj: str) -> str:
    """Nettoie les catégories ou traductions entre crochets (ex: [Analyse], [Évaluation], [Niveau 4])."""
    cleaned = re.sub(
        r"\[(Mémoriser|Comprendre|Appliquer|Analyser|Analyse|Évaluer|Evaluation|Évaluation|Créer|Creation|Création|Niveau\s*\d*)\]",
        "", obj, flags=re.IGNORECASE
    )
    return re.sub(r"\s+", " ", cleaned).strip()


def parse_chapters(raw: str) -> List[Dict]:
    """
    Parse le texte brut LLM du contenu détaillé par chapitre/séance.

    Format attendu du LLM :
        SEANCE: 1
        CHAPITRE: Titre
        OBJECTIFS:
        - Verbe objectif
        SITUATION: Cours intégré
        DUREE: 1h30min
        RENDU: TP
        ---
    """
    chapters: List[Dict] = []
    current: Dict = {}
    in_objectives = False
    in_content = False

    for line in raw.splitlines():
        line_stripped = line.strip()
        if not line_stripped:
            continue

        # Nettoyer les décorateurs de texte en gras/italique Markdown (** ou *)
        clean_line = re.sub(r"\*\*|\*", "", line_stripped).strip()

        # ── Nouvelle Séance ────────────────────────────────────
        if re.match(r"^S[EÉ]ANCE\s*:", clean_line, re.IGNORECASE):
            if current.get("title") or current.get("seance"):
                chapters.append(current)
            seance = re.sub(r"^S[EÉ]ANCE\s*:\s*", "", clean_line, flags=re.IGNORECASE).strip()
            current = {"seance": seance, "title": "", "objectives": [], "content_points": [], "situation": "", "duree": "", "rendu": ""}
            in_objectives = False
            in_content = False
            continue

        # ── Nouveau chapitre ───────────────────────────────────
        if re.match(r"^CHAPITRE\s*:", clean_line, re.IGNORECASE):
            title = re.sub(r"^CHAPITRE\s*:\s*", "", clean_line, flags=re.IGNORECASE).strip()
            if not current:
                current = {"seance": "", "title": title, "objectives": [], "content_points": [], "situation": "", "duree": "", "rendu": ""}
            elif current.get("title"):
                chapters.append(current)
                current = {"seance": "", "title": title, "objectives": [], "content_points": [], "situation": "", "duree": "", "rendu": ""}
            else:
                current["title"] = title
            in_objectives = False
            in_content = False
            continue

        # Si current n'est pas encore initialisé, on ignore les lignes orphelines
        if not current:
            continue

        # ── Section objectifs ──────────────────────────────────
        if re.match(r"^OBJECTIFS?\s*:", clean_line, re.IGNORECASE):
            in_objectives = True
            in_content = False

        elif re.match(r"^CONTENU\s*:", clean_line, re.IGNORECASE):
            in_content = True
            in_objectives = False

        # ── Ligne d'objectif ou de contenu (puce) ────────────────────────────
        elif re.match(r"^[-•*]\s+", clean_line):
            item = clean_objective(re.sub(r"^[-•*]\s+", "", clean_line).strip())
            if item:
                if in_content:
                    current.setdefault("content_points", []).append(item)
                else:
                    current["objectives"].append(item)
            in_objectives = not in_content

        # ── Situation d'apprentissage / Supports ────────────────
        elif re.match(r"^(SITUATION|SUPPORT|SUPPORTS)\s*:", clean_line, re.IGNORECASE):
            val = re.sub(r"^(SITUATION|SUPPORT|SUPPORTS)\s*:\s*", "", clean_line, flags=re.IGNORECASE).strip()
            if any(k in val.lower() for k in ["powerpoint", "ppt", "pdf", "fichier", "slide"]):
                val = "Cours intégré"
            current["situation"] = val
            in_objectives = False
            in_content = False

        # ── Durée ─────────────────────────────────────────────
        elif re.match(r"^DUR[EÉ]E\s*:", clean_line, re.IGNORECASE):
            val = re.sub(r"^DUR[EÉ]E\s*:\s*", "", clean_line, flags=re.IGNORECASE).strip()
            current["duree"] = val

        # ── Rendu ─────────────────────────────────────────────
        elif re.match(r"^RENDU\s*:", clean_line, re.IGNORECASE):
            val = re.sub(r"^RENDU\s*:\s*", "", clean_line, flags=re.IGNORECASE).strip()
            current["rendu"] = val

        # ── Séparateur de chapitre ─────────────────────────────
        elif clean_line == "---":
            if current.get("title") or current.get("seance"):
                chapters.append(current)
                current = {}
                in_objectives = False
                in_content = False

        # ── Continuation objectifs/contenu (ligne sans puce) ───────────────
        elif (in_objectives or in_content) and clean_line:
            if not re.match(r"^[A-ZÉÈÊÀÙ]{3,}\s*:", clean_line):
                item = clean_objective(clean_line)
                if item:
                    if in_content:
                        current.setdefault("content_points", []).append(item)
                    else:
                        current["objectives"].append(item)

    # Dernier chapitre sans séparateur ---
    if current and (current.get("title") or current.get("seance")):
        chapters.append(current)

    # Appliquer les règles de fallback pour les champs absents
    for ch in chapters:
        # Durée : si vide ou valeur inventée générique, marquer comme non spécifiée
        duree = ch.get("duree", "").strip()
        if not duree:
            ch["duree"] = "Non spécifiée"
        # Rendu : si vide, laisser vide (ne pas inventer)
        rendu = ch.get("rendu", "").strip()
        ch["rendu"] = rendu  # garde la valeur brute (vide si absent)
        # Situation : fallback si vide
        situation = ch.get("situation", "").strip()
        if not situation:
            ch["situation"] = "Cours intégré"

    return chapters


def parse_evaluation_table(raw: str) -> List[Dict]:
    """
    Parse le tableau d'évaluation brut LLM.

    Format attendu du LLM :
        COMPETENCE: Définir le concept Big Data
        EVALUATION: Written exam/MCQ, Report/Homework
        ---
    """
    entries: List[Dict] = []
    current: Dict = {}

    for line in raw.splitlines():
        line_stripped = line.strip()
        if not line_stripped:
            continue

        if re.match(r"^COMP[EÉ]TENCE\s*:", line_stripped, re.IGNORECASE):
            if current.get("competence"):
                entries.append(current)
            comp = re.sub(r"^COMP[EÉ]TENCE\s*:\s*", "", line_stripped, flags=re.IGNORECASE).strip()
            current = {"competence": comp, "evaluations": []}

        elif re.match(r"^[EÉ]VALUATION\s*:", line_stripped, re.IGNORECASE):
            ev_str = re.sub(r"^[EÉ]VALUATION\s*:\s*", "", line_stripped, flags=re.IGNORECASE).strip()
            current["evaluations"] = [e.strip() for e in ev_str.split(",") if e.strip()]

        elif line_stripped == "---":
            if current.get("competence"):
                entries.append(current)
                current = {}

    if current.get("competence"):
        entries.append(current)

    return entries


def parse_references(raw: str) -> List[str]:
    """
    Parse les références bibliographiques brutes LLM.
    Supporte :
      - Les préfixes REFERENCE:
      - Les listes à puces (*, -, •)
      - Les listes numérotées (1., [1], 1 -)
    Limite les résultats aux 5 premières références concises.
    """
    if not raw or any(k in raw.lower() for k in ["aucune référence bibliographique explicitement mentionnée", "aucune référence détectée", "aucune référence explicitement"]):
        return []

    refs: List[str] = []


    for line in raw.splitlines():
        line_stripped = line.strip()
        if not line_stripped:
            continue

        # Supprimer le gras ou l'italique Markdown
        clean_line = re.sub(r"\*\*|\*", "", line_stripped).strip()

        ref_str = None
        # Si commence par REFERENCE:
        if re.match(r"^REF[EÉ]RENCE\s*:", clean_line, re.IGNORECASE):
            ref_str = re.sub(r"^REF[EÉ]RENCE\s*:\s*", "", clean_line, flags=re.IGNORECASE).strip()

        # Fallback 1: Si c'est une liste numérotée (ex: "1. Hadoop Book" ou "[1] MongoDB Doc")
        elif re.match(r"^(?:\[?\d+\]?[\.\s\-]+)\s*(.+)$", clean_line):
            m = re.match(r"^(?:\[?\d+\]?[\.\s\-]+)\s*(.+)$", clean_line)
            if m:
                ref_str = m.group(1).strip()

        # Fallback 2: Si c'est une puce (ex: "- Hadoop Book" ou "* MongoDB Doc")
        elif re.match(r"^[-•*]\s+(.+)$", clean_line):
            m = re.match(r"^[-•*]\s+(.+)$", clean_line)
            if m:
                ref_str = m.group(1).strip()

        # Fallback 3: Ligne brute si elle est assez longue
        elif len(clean_line) > 10 and not clean_line.lower().startswith(("voici", "here are", "références", "reference")):
            ref_str = clean_line

        if ref_str and len(ref_str) > 3:
            # Raccourcir si la ligne de référence est exagérément longue (> 120 caractères)
            if len(ref_str) > 120:
                ref_str = ref_str[:117] + "..."
            if ref_str not in refs:
                refs.append(ref_str)

    # Limiter à 5 références au maximum
    return refs[:5]


# ═══════════════════════════════════════════════════════════════════════════════
# FORMATEURS — convertissent les structures Python en Markdown
# ═══════════════════════════════════════════════════════════════════════════════

EVAL_TYPES = [
    "Oral assessment",
    "Written exam/MCQ",
    "Report/Homework",
    "Presentation",
    "TP",
    "Project",
]


def format_aa_table(classified_outcomes: Dict) -> str:
    """
    Génère le tableau AA au format fiche module institutionnel.

    Exemple de sortie :
        | Code | Acquis d'apprentissage | Niveau (*) |
        |---|---|---|
        | AA1 | Définir le concept Big Data | 1 |
        | AA2 | Expliquer le fonctionnement HDFS | 2 |
    """
    headers = ["Acquis d'apprentissage", "Niveau d'approfondissement (*)"]
    lines = [
        "| Code | " + " | ".join(headers) + " |",
        "|---|" + "---|" * len(headers),
    ]

    def sort_key(k: str) -> int:
        m = re.search(r"\d+", k)
        return int(m.group()) if m else 9999

    for aa_id in sorted(classified_outcomes, key=sort_key):
        info = classified_outcomes[aa_id]
        content = info.get("content", "").replace("|", "\\|")
        niveau = info.get("niveau") if info.get("niveau") is not None else "—"
        lines.append(f"| {aa_id} | {content} | {niveau} |")

    lines.append("")
    lines.append(
        "*\\* (1 : Mémoriser, 2 : Comprendre, 3 : Appliquer, "
        "4 : Analyser, 5 : Évaluer, 6 : Créer)*"
    )
    return "\n".join(lines)


def format_chapters(chapters: List[Dict]) -> str:
    """
    Formate le contenu détaillé par chapitre et séance.

    Chaque chapitre génère un bloc :
        ### Séance X – Chapitre X : Titre
          - Objectif 1
          - Objectif 2
        | Situation | Cours intégré |
        | Durée     | 1h30min       |
        | Rendu(s)  | TP            |
    """
    if not chapters:
        return "*Aucun chapitre extrait.*"

    lines: List[str] = []
    for i, ch in enumerate(chapters, 1):
        seance_num = str(ch.get("seance") or i).strip()
        title_raw = ch.get("title", "")
        chapter_num = seance_num

        # Détecter un numéro de chapitre explicite dans le titre
        chapter_match = re.match(
            r"^(?:[Cc]hapitre|[Cc]hap|[Cc]h|Chapter)\s*(\d+)\s*[:\-\.]?\s*(.*)$",
            title_raw,
            re.IGNORECASE,
        )
        if chapter_match:
            chapter_num = chapter_match.group(1)
            clean_title = chapter_match.group(2).strip()
        else:
            clean_title = re.sub(r"^(?:[Cc]hapitre|[Cc]hap|[Cc]h|Chapter)\s*\d*[\s:\-]*", "", title_raw).strip()

        if not clean_title:
            clean_title = title_raw.strip()

        header_text = f"Séance {seance_num} – Chapitre {chapter_num}"
        if clean_title:
            header_text += f" : {clean_title}"
        lines.append(f"### {header_text}")
        lines.append("")

        for obj in ch.get("objectives", []):
            lines.append(f"  - {obj}")

        if not ch.get("objectives"):
            lines.append("  *Aucun objectif extrait.*")

        content_points = ch.get("content_points", [])
        if content_points:
            lines.append("")
            lines.append("**Contenu détaillé :**")
            for point in content_points:
                lines.append(f"  - {point}")

        lines.append("")
        lines.append(f"| **Situation(s) d'apprentissage** | {ch.get('situation', '')} |")
        lines.append("|---|---|")
        lines.append(f"| **Durée** | {ch.get('duree', '')} |")
        lines.append(f"| **Rendu(s)** | {ch.get('rendu', '')} |")
        lines.append("")

    return "\n".join(lines)


def format_evaluation_table(entries: List[Dict]) -> str:
    """
    Formate le tableau d'évaluation croisée (compétences × modes).

    Exemple de sortie :
        | Compétence | Oral | Written | TP | ... |
        |---|---|---|---|---|
        | Définir Big Data | | X | | X | |
    """
    if not entries:
        return "*Tableau d'évaluation non généré.*"

    header = "| Compétence | " + " | ".join(EVAL_TYPES) + " |"
    sep = "|---|" + "---|" * len(EVAL_TYPES)
    lines = [header, sep]

    for entry in entries:
        comp = entry.get("competence", "").replace("|", "\\|")
        evals = entry.get("evaluations", [])
        cells = []
        for et in EVAL_TYPES:
            # Correspondance souple (insensible à la casse, correspondance partielle)
            matched = any(
                et.lower() in e.lower() or e.lower() in et.lower()
                for e in evals
            )
            cells.append("X" if matched else "")
        lines.append(f"| {comp} | " + " | ".join(cells) + " |")

    return "\n".join(lines)


def format_references(refs: List[str]) -> str:
    """Formate les références bibliographiques."""
    if not refs or any("aucune" in r.lower() and "référence" in r.lower() and "explicitement" in r.lower() for r in refs):
        return "Aucune référence bibliographique explicitement mentionnée"

    lines = ["| Références bibliographiques |", "|---|"]
    for ref in refs:
        lines.append(f"| {ref} |")
    return "\n".join(lines)



# ═══════════════════════════════════════════════════════════════════════════════
# ASSEMBLEUR PRINCIPAL — fiche module complète
# ═══════════════════════════════════════════════════════════════════════════════

def format_fiche_module(fiche_data: Dict) -> str:
    """
    Assemble la fiche module complète en Markdown à partir du dict généré
    par fiche_generator.generate_complete_fiche().

    Sections produites (conforme au modèle ESPRIT) :
        1. Entête institutionnel
        2. Objectif du module
        3. Mode d'évaluation
        4. Acquis d'apprentissage (tableau Bloom)
        5. Contenu détaillé (chapitres)
        6. Évaluation croisée
        7. Références bibliographiques
    """
    meta = fiche_data.get("metadata", {})
    classified = fiche_data.get("classified_outcomes", {})
    chapters_raw = fiche_data.get("chapters_raw", "")
    eval_raw = fiche_data.get("eval_raw", "")
    refs_raw = fiche_data.get("references_raw", "")

    # Parse les sorties LLM
    chapters = parse_chapters(chapters_raw)
    eval_entries = parse_evaluation_table(eval_raw)
    refs = parse_references(refs_raw)

    module_name = meta.get("module_name", "Module")
    module_code = meta.get("code", "CODE")

    lines: List[str] = []

    # ── 1. ENTÊTE ─────────────────────────────────────────────────────────────
    # Titre principal = nom de la matière uniquement
    lines += [
        f"# {module_name}",
        f"**Dernière mise à jour :** {meta.get('last_update', '')}",
        "",
        "| Code | HE | HNE | ECTS |",
        "|---|---|---|---|",
        f"| {module_code} | {meta.get('he', '')} | {meta.get('hne', '')} | {meta.get('ects', '')} |",
        "",
        f"**Responsable Module :** {meta.get('responsable', '')}",
        "",
        f"**Enseignants – Intervenants :** {meta.get('enseignants', '')}",
        "",
        f"**Unité pédagogique :** {meta.get('unite_pedagogique', '')}",
        "",
        f"**Unité d'enseignement :** {meta.get('unite_enseignement', '')}",
        "",
        f"**Prérequis :** {meta.get('prerequis', '')}",
        "",
        f"**Niveaux et Options :** {meta.get('niveaux', '')}",
        "",
        "---",
    ]

    # ── 2. OBJECTIF DU MODULE ─────────────────────────────────────────────────
    lines += [
        "",
        "## Objectif du module",
        "",
        fiche_data.get("objective", "*Non généré.*"),
        "",
        "---",
    ]

    # ── 3. MODE D'ÉVALUATION ──────────────────────────────────────────────────
    lines += [
        "",
        "## Mode d'évaluation",
        "",
        "La moyenne de ce module est calculée comme suit :",
        "",
        f"> **Moyenne ({module_code}) = contrôle continu × 40% + Examen × 60%**",
        "",
        (
            "La note du contrôle continu est la moyenne des travaux pratiques présentiels "
            "et les travaux individuels non présentiels (Homework) et les workshops "
            "pratiques à la fin de chaque période."
        ),
        "",
        "---",
    ]

    # ── 4. ACQUIS D'APPRENTISSAGE ─────────────────────────────────────────────
    lines += [
        "",
        "## Acquis d'apprentissage",
        "",
        "À la validation de ce module l'étudiant sera capable de :",
        "",
        format_aa_table(classified),
        "",
        "---",
    ]

    # ── 5. CONTENU DÉTAILLÉ ───────────────────────────────────────────────────
    lines += [
        "",
        "## Contenu détaillé",
        "",
    ]
    if chapters:
        lines.append(format_chapters(chapters))
    else:
        # Fallback : afficher le brut si le parsing a échoué
        lines += [
            "*Note : format des chapitres non reconnu — sortie brute LLM ci-dessous.*",
            "",
            "```",
            chapters_raw,
            "```",
            "",
        ]
    lines.append("---")

    # ── 6. ÉVALUATION ─────────────────────────────────────────────────────────
    lines += [
        "",
        "## Évaluation",
        "",
        format_evaluation_table(eval_entries),
        "",
        "---",
    ]

    # ── 7. RÉFÉRENCES ─────────────────────────────────────────────────────────
    lines += [
        "",
        "## Références",
        "",
        format_references(refs),
        "",
    ]

    return "\n".join(lines)
