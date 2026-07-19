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
            current = {"seance": seance, "title": "", "objectives": [], "situation": "", "duree": "", "rendu": ""}
            in_objectives = False
            continue

        # ── Nouveau chapitre ───────────────────────────────────
        if re.match(r"^CHAPITRE\s*:", clean_line, re.IGNORECASE):
            title = re.sub(r"^CHAPITRE\s*:\s*", "", clean_line, flags=re.IGNORECASE).strip()
            if not current:
                current = {"seance": "", "title": title, "objectives": [], "situation": "", "duree": "", "rendu": ""}
            elif current.get("title"):
                chapters.append(current)
                current = {"seance": "", "title": title, "objectives": [], "situation": "", "duree": "", "rendu": ""}
            else:
                current["title"] = title
            in_objectives = False
            continue

        # Si current n'est pas encore initialisé, on ignore les lignes orphelines
        if not current:
            continue

        # ── Section objectifs ──────────────────────────────────
        if re.match(r"^OBJECTIFS?\s*:", clean_line, re.IGNORECASE):
            in_objectives = True

        # ── Ligne d'objectif (puce) ────────────────────────────
        elif re.match(r"^[-•*]\s+", clean_line):
            obj = re.sub(r"^[-•*]\s+", "", clean_line).strip()
            if obj:
                current["objectives"].append(obj)
            in_objectives = True

        # ── Situation d'apprentissage / Supports ────────────────
        elif re.match(r"^(SITUATION|SUPPORT|SUPPORTS)\s*:", clean_line, re.IGNORECASE):
            val = re.sub(r"^(SITUATION|SUPPORT|SUPPORTS)\s*:\s*", "", clean_line, flags=re.IGNORECASE).strip()
            current["situation"] = val
            in_objectives = False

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

        # ── Continuation objectifs (ligne sans puce) ───────────
        elif in_objectives and clean_line:
            # Ignore si c'est une balise (ex: SITUATION: ...)
            if not re.match(r"^[A-ZÉÈÊÀÙ]{3,}\s*:", clean_line):
                current["objectives"].append(clean_line)

    # Dernier chapitre sans séparateur ---
    if current and (current.get("title") or current.get("seance")):
        chapters.append(current)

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
    """
    refs: List[str] = []

    for line in raw.splitlines():
        line_stripped = line.strip()
        if not line_stripped:
            continue

        # Supprimer le gras ou l'italique Markdown
        clean_line = re.sub(r"\*\*|\*", "", line_stripped).strip()

        # Si commence par REFERENCE:
        if re.match(r"^REF[EÉ]RENCE\s*:", clean_line, re.IGNORECASE):
            ref = re.sub(r"^REF[EÉ]RENCE\s*:\s*", "", clean_line, flags=re.IGNORECASE).strip()
            if ref:
                refs.append(ref)
            continue

        # Fallback 1: Si c'est une liste numérotée (ex: "1. Hadoop Book" ou "[1] MongoDB Doc")
        numbered_match = re.match(r"^(?:\[?\d+\]?[\.\s\-]+)\s*(.+)$", clean_line)
        if numbered_match:
            ref = numbered_match.group(1).strip()
            if ref and len(ref) > 5:
                refs.append(ref)
            continue

        # Fallback 2: Si c'est une puce (ex: "- Hadoop Book" ou "* MongoDB Doc")
        bullet_match = re.match(r"^[-•*]\s+(.+)$", clean_line)
        if bullet_match:
            ref = bullet_match.group(1).strip()
            if ref and len(ref) > 5:
                refs.append(ref)
            continue

        # Fallback 3: Ligne brute si elle est assez longue
        if len(clean_line) > 10 and not clean_line.lower().startswith(("voici", "here are", "références")):
            refs.append(clean_line)

    return refs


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
        ### Séance X - Chapitre : Titre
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
        title = ch.get("title", "")
        seance = ch.get("seance", "")

        header_parts = []
        if seance:
            header_parts.append(f"Séance {seance}")
        else:
            header_parts.append(f"Séance {i}")

        if title:
            # Éviter la duplication "Chapitre Y : Chapitre Y : ..."
            if not re.match(r"^[Cc]hapitre\s+\d+", title):
                header_parts.append(f"Chapitre : {title}")
            else:
                header_parts.append(title)
        else:
            header_parts.append("Chapitre non spécifié")

        lines.append(f"### {' - '.join(header_parts)}")
        lines.append("")

        for obj in ch.get("objectives", []):
            lines.append(f"  - {obj}")

        if not ch.get("objectives"):
            lines.append("  *Aucun objectif extrait.*")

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
    if not refs:
        return "*Aucune référence détectée.*"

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
    lines += [
        f"# Module : {module_name}",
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
