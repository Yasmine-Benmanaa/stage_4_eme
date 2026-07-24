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
    Accepte des mots-clés en français ET en anglais et résiste aux variations de format.
    """
    chapters: List[Dict] = []
    current: Dict = {}
    in_objectives = False
    in_content = False
    expect_state = None

    has_english_kw = any(kw in raw.lower() for kw in ["session", "chapter", "objective", "learning situation", "duration", "output", "topic", "deliverable"])

    for line in raw.splitlines():
        line_stripped = line.strip()
        if not line_stripped:
            continue

        clean_line = re.sub(r"\*\*|\*", "", line_stripped).strip()

        # Handle bullets that are actually headers
        m_bullet = re.match(r"^[-•*]\s+(.*)", clean_line)
        if m_bullet:
            content_after_bullet = m_bullet.group(1).strip()
            if re.match(r"^(CHAPITRE|CHAPTER|TOPIC|DUR[EÉ]E|DURATION|RENDU|OUTPUT|DELIVERABLE|DELIVERY|SITUATION|SUPPORT|SUPPORTS|LEARNING SITUATION(S)?)\b", content_after_bullet, re.IGNORECASE):
                clean_line = content_after_bullet
                m_bullet = None

        if expect_state:
            val = clean_line
            if expect_state == "situation":
                if any(k in val.lower() for k in ["powerpoint", "ppt", "pdf", "fichier", "slide"]):
                    val = "Integrated Course" if has_english_kw else "Cours intégré"
                current["situation"] = val
            elif expect_state == "duration":
                current["duree"] = val
            elif expect_state == "output":
                current["rendu"] = val
            expect_state = None
            continue

        # ── Nouvelle Séance ────────────────────────────────────
        seance_match = re.match(r"^(S[EÉ]ANCE|SESSION)\s*(:|\d+)", clean_line, re.IGNORECASE)
        if seance_match:
            if current.get("title") or current.get("seance"):
                chapters.append(current)
            
            m = re.match(r"^(S[EÉ]ANCE|SESSION)\s*[:\-\–]?\s*(\d+)?(.*)", clean_line, re.IGNORECASE)
            seance = m.group(2).strip() if m and m.group(2) else ""
            rest = m.group(3).strip() if m and m.group(3) else ""
            
            current = {"seance": seance, "title": "", "objectives": [], "content_points": [], "situation": "", "duree": "", "rendu": ""}
            
            m_chap = re.search(r"(CHAPITRE|CHAPTER)\s*\d*\s*[:\-\–]\s*(.*)", rest, re.IGNORECASE)
            if m_chap:
                current["title"] = m_chap.group(2).strip()
            else:
                clean_rest = re.sub(r"^[^\w]*", "", rest)
                if clean_rest:
                    current["title"] = clean_rest

            in_objectives = False
            in_content = False
            continue

        # ── Nouveau chapitre (Topic/Chapter) ───────────────────
        chap_match = re.match(r"^(CHAPITRE|CHAPTER|TOPIC)\s*(:|\d+|\s*[-–])", clean_line, re.IGNORECASE)
        if chap_match:
            if current.get("title") or current.get("seance"):
                chapters.append(current)
                current = {"seance": "", "title": "", "objectives": [], "content_points": [], "situation": "", "duree": "", "rendu": ""}
            elif not current:
                current = {"seance": "", "title": "", "objectives": [], "content_points": [], "situation": "", "duree": "", "rendu": ""}
                
            rest = re.sub(r"^(CHAPITRE|CHAPTER|TOPIC)\s*[:\-\–]?\s*\d*\s*[:\-\–]?\s*", "", clean_line, flags=re.IGNORECASE).strip()
            rest = re.sub(r"\(Bloom[^)]*\)", "", rest, flags=re.IGNORECASE).strip()
            current["title"] = rest
            in_objectives = False
            in_content = False
            continue

        if not current:
            continue

        # ── Section objectifs ──────────────────────────────────
        if re.match(r"^(OBJECTIFS?|OBJECTIVES?)\s*($|:)", clean_line, re.IGNORECASE):
            in_objectives = True
            in_content = False
            m = re.match(r"^(OBJECTIFS?|OBJECTIVES?)\s*:(.+)", clean_line, re.IGNORECASE)
            if m:
                item = clean_objective(m.group(2).strip())
                if item:
                    current["objectives"].append(item)
            continue

        # ── Section contenu ──────────────────────────────────
        if re.match(r"^(CONTENU|CONTENT|DETAILED CONTENT)\s*($|:)", clean_line, re.IGNORECASE):
            in_content = True
            in_objectives = False
            m = re.match(r"^(CONTENU|CONTENT|DETAILED CONTENT)\s*:(.+)", clean_line, re.IGNORECASE)
            if m:
                item = clean_objective(m.group(2).strip())
                if item:
                    current.setdefault("content_points", []).append(item)
            continue

        # ── Situation d'apprentissage / Supports ────────────────
        situ_match = re.match(r"^(SITUATION|SUPPORT|SUPPORTS|LEARNING SITUATION(S)?)\s*($|:)", clean_line, re.IGNORECASE)
        if situ_match:
            m = re.match(r"^(SITUATION|SUPPORT|SUPPORTS|LEARNING SITUATION(S)?)\s*:\s*(.+)", clean_line, re.IGNORECASE)
            if m:
                val = m.group(3).strip()
                if any(k in val.lower() for k in ["powerpoint", "ppt", "pdf", "fichier", "slide"]):
                    val = "Integrated Course" if has_english_kw else "Cours intégré"
                current["situation"] = val
            else:
                expect_state = "situation"
            in_objectives = False
            in_content = False
            continue

        # ── Durée ─────────────────────────────────────────────
        dur_match = re.match(r"^(DUR[EÉ]E|DURATION)\s*($|:)", clean_line, re.IGNORECASE)
        if dur_match:
            m = re.match(r"^(DUR[EÉ]E|DURATION)\s*:\s*(.+)", clean_line, re.IGNORECASE)
            if m:
                current["duree"] = m.group(2).strip()
            else:
                expect_state = "duration"
            in_objectives = False
            in_content = False
            continue

        # ── Rendu ─────────────────────────────────────────────
        ren_match = re.match(r"^(RENDU|OUTPUTS?|DELIVERABLES?|DELIVERY)\s*($|:)", clean_line, re.IGNORECASE)
        if ren_match:
            m = re.match(r"^(RENDU|OUTPUTS?|DELIVERABLES?|DELIVERY)\s*:\s*(.+)", clean_line, re.IGNORECASE)
            if m:
                current["rendu"] = m.group(2).strip()
            else:
                expect_state = "output"
            in_objectives = False
            in_content = False
            continue

        # ── Séparateur de chapitre ─────────────────────────────
        if clean_line == "---":
            if current.get("title") or current.get("seance"):
                chapters.append(current)
                current = {}
                in_objectives = False
                in_content = False
            continue

        # ── Ligne d'objectif ou de contenu (puce ou normal) ────────────────────────────
        if m_bullet:
            item = clean_objective(m_bullet.group(1).strip())
            item = re.sub(r"\(Bloom[^)]*\)", "", item, flags=re.IGNORECASE).strip()
            
            if item:
                if not in_objectives and not in_content:
                    in_objectives = True
                
                if in_content:
                    current.setdefault("content_points", []).append(item)
                else:
                    current["objectives"].append(item)
            continue
            
        elif (in_objectives or in_content) and clean_line:
            if not re.match(r"^[A-ZÉÈÊÀÙA-Z]{3,}\s*:", clean_line):
                item = clean_objective(clean_line)
                item = re.sub(r"\(Bloom[^)]*\)", "", item, flags=re.IGNORECASE).strip()
                if item:
                    if in_content:
                        current.setdefault("content_points", []).append(item)
                    else:
                        current["objectives"].append(item)

    if current and (current.get("title") or current.get("seance")):
        chapters.append(current)

    for ch in chapters:
        duree = ch.get("duree", "").strip()
        if not duree:
            ch["duree"] = "Not specified" if has_english_kw else "Non spécifiée"
        rendu = ch.get("rendu", "").strip()
        ch["rendu"] = rendu
        situation = ch.get("situation", "").strip()
        if not situation:
            ch["situation"] = "Integrated Course" if has_english_kw else "Cours intégré"

    return chapters


def parse_evaluation_table(raw: str) -> List[Dict]:
    """
    Parse le tableau d'évaluation brut LLM.
    Accepte des mots-clés en français ET en anglais.
    Gère aussi les tableaux Markdown et les mises en page simples en texte brut.
    """
    entries: List[Dict] = []
    current: Dict = {}
    lines = raw.splitlines()

    if not raw or not raw.strip():
        return []

    # Détection de tableau Markdown
    if any(line.strip().startswith('|') for line in lines):
        headers = []
        for line in lines:
            line_stripped = line.strip()
            if not line_stripped.startswith('|'):
                continue
            parts = [p.strip() for p in line_stripped.split('|')[1:-1]]
            if not parts:
                continue
            
            # Ligne de séparation Markdown
            if all(re.match(r"^[\-\s:]+$", p) for p in parts):
                continue
                
            # Headers
            if not headers and any("comp" in p.lower() for p in parts):
                headers = parts
                continue
                
            # Rows
            if headers:
                comp = parts[0]
                if not comp: continue
                evals = []
                for i in range(1, min(len(parts), len(headers))):
                    val = parts[i].lower()
                    if val in ["x", "oui", "yes", "true", "vrai", "✓"] or "x" in val:
                        evals.append(headers[i])
                if comp:
                    entries.append({"competence": comp, "evaluations": evals})
        if entries:
            return entries

    # Fallback simple pour les tableaux en texte brut
    header_keywords = ["competence", "compétence", "oral", "written", "report", "presentation", "tp", "project", "assessment", "évaluation"]
    for line in lines:
        line_stripped = line.strip()
        if not line_stripped:
            continue

        if re.match(r"^(COMP[EÉ]TENCE|COMPETENCE)\s*:", line_stripped, re.IGNORECASE):
            if current.get("competence"):
                entries.append(current)
            comp = re.sub(r"^(COMP[EÉ]TENCE|COMPETENCE)\s*:\s*", "", line_stripped, flags=re.IGNORECASE).strip()
            current = {"competence": comp, "evaluations": []}

        elif re.match(r"^([EÉ]VALUATION|EVALUATION|ASSESSMENT)\s*:", line_stripped, re.IGNORECASE):
            ev_str = re.sub(r"^([EÉ]VALUATION|EVALUATION|ASSESSMENT)\s*:\s*", "", line_stripped, flags=re.IGNORECASE).strip()
            current["evaluations"] = [e.strip() for e in ev_str.split(",") if e.strip()]

        elif re.match(r"^(oral|written|report|presentation|tp|project|assessment|évaluation|compétence)", line_stripped, re.IGNORECASE):
            if current.get("competence") and not current.get("evaluations"):
                current["evaluations"] = []

        elif re.match(r"^[xX]$", line_stripped) or re.match(r"^([xX]\s*){1,}$", line_stripped):
            if current.get("competence"):
                current.setdefault("evaluations", []).append("X")

        elif line_stripped == "---":
            if current.get("competence"):
                entries.append(current)
                current = {}

        elif current.get("competence") and not re.match(r"^(?:" + "|".join(re.escape(k) for k in header_keywords) + r")", line_stripped, re.IGNORECASE):
            if not current.get("evaluations"):
                if current.get("competence") and current["competence"].lower() in {"evaluation", "évaluation", "assessment"}:
                    current["competence"] = ""
                current["competence"] = f"{current['competence']} {line_stripped}".strip() if current.get("competence") else line_stripped
            else:
                # Détecter un nouveau critère/compétence lorsque la ligne ne ressemble pas à une évaluation
                if current.get("competence") and current.get("evaluations") and not re.match(r"^(x|yes|oui|true|vrai|✓)", line_stripped, re.IGNORECASE):
                    entries.append(current)
                    current = {"competence": line_stripped, "evaluations": []}
                else:
                    current.setdefault("evaluations", []).append(line_stripped)

        elif not current.get("competence") and line_stripped and not re.match(r"^(?:" + "|".join(re.escape(k) for k in header_keywords) + r")", line_stripped, re.IGNORECASE):
            current = {"competence": line_stripped, "evaluations": []}

    if current.get("competence"):
        entries.append(current)

    return entries


def parse_references(raw: str) -> List[str]:
    """
    Parse les références bibliographiques brutes LLM.
    Supporte des mots-clés en français ET en anglais.
    Supporte :
      - Les préfixes REFERENCE: ou REFERENCES:
      - Les listes à puces (*, -, •)
      - Les listes numérotées (1., [1], 1 -)
    Limite les résultats aux 5 premières références concises.
    """
    no_ref_keywords = [
        "aucune référence bibliographique explicitement mentionnée",
        "aucune référence détectée",
        "aucune référence explicitement",
        "no bibliographic references explicitly mentioned",
        "no references detected",
        "no references explicitly"
    ]
    if not raw or any(k in raw.lower() for k in no_ref_keywords):
        return []

    refs: List[str] = []

    for line in raw.splitlines():
        line_stripped = line.strip()
        if not line_stripped:
            continue

        # Supprimer le gras ou l'italique Markdown
        clean_line = re.sub(r"\*\*|\*", "", line_stripped).strip()
        if re.match(r"^(bibliographic references|références bibliographiques|references|références)$", clean_line, re.IGNORECASE):
            continue

        ref_str = None
        # Si commence par REFERENCE: ou REFERENCES: (français ou anglais)
        if re.match(r"^(REF[EÉ]RENCE|REFERENCE|REFERENCES)\s*:", clean_line, re.IGNORECASE):
            ref_str = re.sub(r"^(REF[EÉ]RENCE|REFERENCE|REFERENCES)\s*:\s*", "", clean_line, flags=re.IGNORECASE).strip()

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
        elif len(clean_line) > 10 and not clean_line.lower().startswith(("voici", "here are", "références", "reference", "references")):
            ref_str = clean_line

        if ref_str and len(ref_str) > 3:
            # Raccourcir si la ligne de référence est exagérément longue (> 120 caractères)
            if len(ref_str) > 120:
                ref_str = ref_str[:117] + "..."
            if ref_str not in refs:
                refs.append(ref_str)

    # Limiter à 5 références au maximum
    return refs[:5]


def parse_raw_fiche_text(raw_text: str) -> Dict:
    """
    Parse un texte brut de fiche module (provenant d'un PDF/DOCX)
    et extrait un dictionnaire structuré `fiche_data` compatible
    avec `generate_complete_fiche` et les générateurs de PDF/DOCX.
    Supprime les artefacts de scan/OCR comme [OCR Image Page X], # Page X, etc.
    """
    # 1. Nettoyer le texte : supprimer les artefacts OCR/numéros de page
    cleaned_lines = []
    for line in raw_text.split("\n"):
        stripped = line.strip()
        # Ignorer les artefacts connus
        if (
            not stripped
            or stripped.startswith("[OCR Image Page")
            or stripped.startswith("# Page")
            or stripped.startswith("Page ")
            or stripped.startswith("---")
            or all(c in "-=_*" for c in stripped)
        ):
            continue
        cleaned_lines.append(line)  # conserver les indentations initiales

    cleaned_text = "\n".join(cleaned_lines)
    lines = [line.rstrip() for line in cleaned_text.split("\n")]  # conserver les \n pour le parsing

    # Initialiser le fiche_data vide
    fiche_data = {
        "metadata": {
            "module_name": "Module",
            "last_update": "",
            "code": "",
            "he": "",
            "hne": "",
            "ects": "",
            "responsable": "",
            "enseignants": "",
            "unite_pedagogique": "",
            "unite_enseignement": "",
            "prerequis": "",
            "niveaux": "",
        },
        "objective": "",
        "classified_outcomes": {},
        "chapters_raw": "",
        "eval_raw": "",
        "references_raw": "",
    }

    # Définir les marqueurs de section en FR et EN
    section_markers = {
        "objective": [
            r"##?\s*Objectif du module",
            r"##?\s*Module Objective"
        ],
        "mode_eval": [
            r"##?\s*Mode d'évaluation",
            r"##?\s*Evaluation Mode"
        ],
        "learning_outcomes": [
            r"##?\s*Acquis d'apprentissage",
            r"##?\s*Learning Outcomes"
        ],
        "detailed_content": [
            r"##?\s*Contenu détaillé",
            r"##?\s*Detailed Content"
        ],
        "evaluation": [
            r"##?\s*Évaluation",
            r"##?\s*Evaluation"
        ],
        "references": [
            r"##?\s*Références",
            r"##?\s*References"
        ],
    }
    plain_section_markers = {
        "objective": [r"^module objective$", r"^objectif du module$"],
        "mode_eval": [r"^evaluation mode$", r"^mode d'évaluation$"],
        "learning_outcomes": [r"^learning outcomes$", r"^acquis d'apprentissage$"],
        "detailed_content": [r"^detailed content$", r"^contenu détaillé$"],
        "evaluation": [r"^evaluation$", r"^évaluation$"],
        "references": [r"^bibliographic references$", r"^références bibliographiques$", r"^references$", r"^références$"],
    }

    def find_section_start(start_idx, markers, plain_markers=None):
        """Trouve l'index de la ligne où commence la section correspondant aux marqueurs"""
        for i in range(start_idx, len(lines)):
            line = lines[i].strip()
            for marker in markers:
                if re.match(marker, line, re.IGNORECASE):
                    return i
            if plain_markers:
                line_key = re.sub(r"\s+", " ", line).strip().lower()
                for marker in plain_markers:
                    if re.match(marker, line_key):
                        return i
        return None

    # Parse l'entête (titre, metadata)
    i = 0
    # Titre du module (premier # ou Fiche Module)
    while i < len(lines) and not lines[i].strip():
        i +=1
    if i < len(lines):
        line = lines[i].strip()
        if line.startswith("#"):
            fiche_data["metadata"]["module_name"] = line.lstrip("#").strip()
        elif "Fiche Module" in line or "Module Sheet" in line:
            # Extraire le nom du module si présent après "Fiche Module : "
            parts = re.split(r"Fiche Module\s*[:\-]\s*|Module Sheet\s*[:\-]\s*", line, flags=re.IGNORECASE)
            if len(parts) > 1:
                fiche_data["metadata"]["module_name"] = parts[-1].strip()
        i +=1

    # Chercher les métadonnées (Code, HE, HNE, ECTS, responsable, etc.)
    # On les extrait des lignes jusqu'à la section Objective
    objective_start = find_section_start(i, section_markers["objective"], plain_section_markers["objective"]) or len(lines)
    metadata_text = "\n".join(lines[i:objective_start])
    
    # Extraire les champs du tableau Code/HE/HNE/ECTS (via regex ou recherche de lignes)
    code_match = re.search(r"\|\s*Code\s*\|\s*([^|]*)\|", metadata_text, re.IGNORECASE)
    if code_match:
        fiche_data["metadata"]["code"] = code_match.group(1).strip()
    he_match = re.search(r"\|\s*HE\s*\|\s*([^|]*)\|", metadata_text, re.IGNORECASE)
    if he_match:
        fiche_data["metadata"]["he"] = he_match.group(1).strip()
    hne_match = re.search(r"\|\s*HNE\s*\|\s*([^|]*)\|", metadata_text, re.IGNORECASE)
    if hne_match:
        fiche_data["metadata"]["hne"] = hne_match.group(1).strip()
    ects_match = re.search(r"\|\s*ECTS\s*\|\s*([^|]*)\|", metadata_text, re.IGNORECASE)
    if ects_match:
        fiche_data["metadata"]["ects"] = ects_match.group(1).strip()

    # Extraire les autres métadonnées via les paires Label: Valeur
    meta_label_patterns = [
        ("last_update", r"(?:Dernière mise à jour|Last Update)\s*[:\-]\s*(.*)", re.IGNORECASE),
        ("responsable", r"(?:Responsable Module|Module Manager)\s*[:\-]\s*(.*)", re.IGNORECASE),
        ("enseignants", r"(?:Enseignants – Intervenants|Teachers – Instructors)\s*[:\-]\s*(.*)", re.IGNORECASE),
        ("unite_pedagogique", r"(?:Unité pédagogique|Pedagogical Unit)\s*[:\-]\s*(.*)", re.IGNORECASE),
        ("unite_enseignement", r"(?:Unité d'enseignement|Teaching Unit)\s*[:\-]\s*(.*)", re.IGNORECASE),
        ("prerequis", r"(?:Prérequis|Prerequisites)\s*[:\-]\s*(.*)", re.IGNORECASE),
        ("niveaux", r"(?:Niveaux et Options|Levels and Options)\s*[:\-]\s*(.*)", re.IGNORECASE),
    ]
    for key, pattern, flags in meta_label_patterns:
        match = re.search(pattern, metadata_text, flags)
        if match:
            fiche_data["metadata"][key] = match.group(1).strip()

    # Parse chaque section
    i = objective_start if objective_start is not None else i
    # Section Objective
    mode_eval_start = find_section_start(i, section_markers["mode_eval"], plain_section_markers["mode_eval"]) or len(lines)
    fiche_data["objective"] = "\n".join([line.rstrip() for line in lines[i+1:mode_eval_start] if line.strip()]).strip()
    i = mode_eval_start

    # Section Mode d'évaluation (on ignore le contenu, car c'est toujours le même)
    learning_outcomes_start = find_section_start(i, section_markers["learning_outcomes"], plain_section_markers["learning_outcomes"]) or len(lines)
    i = learning_outcomes_start

    # Section Acquis d'apprentissage
    detailed_content_start = find_section_start(i, section_markers["detailed_content"], plain_section_markers["detailed_content"]) or len(lines)
    lo_text = "\n".join(lines[i+1:detailed_content_start])
    # Extraire les AA et leur niveau (AA1, AA2, etc.)
    aa_pattern = re.compile(r"(AA\d+)\s*[:\-]?\s*(.*?)\s*[:\-]?\s*(\d+)", re.DOTALL | re.IGNORECASE)
    # Alternative : parser le tableau Markdown des AA
    table_match = re.search(r"\| Code \|.*?\n.*?\n((?:\|.*?\|\n)*)", lo_text, re.DOTALL)
    if table_match:
        # Parse le tableau Markdown
        table_lines = table_match.group(1).strip().split("\n")
        for t_line in table_lines:
            cells = [c.strip() for c in t_line.split("|")[1:-1]]  # enlever les | de début/fin
            if len(cells) >=3:
                aa_id = cells[0].strip()
                content = cells[1].strip()
                niveau = cells[2].strip()
                if aa_id.startswith("AA"):
                    try:
                        niveau_int = int(niveau)
                    except ValueError:
                        niveau_int = None
                    fiche_data["classified_outcomes"][aa_id] = {
                        "content": content,
                        "niveau": niveau_int
                    }
    else:
        # Fallback: parse avec regex AA\d+
        for match in aa_pattern.finditer(lo_text):
            aa_id = match.group(1).upper()
            content = match.group(2).strip()
            niveau_str = match.group(3)
            try:
                niveau = int(niveau_str)
            except ValueError:
                niveau = None
            fiche_data["classified_outcomes"][aa_id] = {"content": content, "niveau": niveau}
    i = detailed_content_start

    # Section Contenu détaillé (chapitres)
    evaluation_start = find_section_start(i, section_markers["evaluation"], plain_section_markers["evaluation"]) or len(lines)
    fiche_data["chapters_raw"] = "\n".join([line.rstrip() for line in lines[i+1:evaluation_start] if line.strip()]).strip()
    i = evaluation_start

    # Section Évaluation
    references_start = find_section_start(i, section_markers["references"], plain_section_markers["references"]) or len(lines)
    fiche_data["eval_raw"] = "\n".join([line.rstrip() for line in lines[i+1:references_start] if line.strip()]).strip()
    i = references_start

    # Section Références
    fiche_data["references_raw"] = "\n".join([line.rstrip() for line in lines[i+1:] if line.strip()]).strip()

    return fiche_data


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


def format_aa_table(classified_outcomes: Dict, language: str = "fr") -> str:
    """
    Génère le tableau AA au format fiche module institutionnel.

    Exemple de sortie :
        | Code | Acquis d'apprentissage | Niveau (*) |
        |---|---|---|
        | AA1 | Définir le concept Big Data | 1 |
        | AA2 | Expliquer le fonctionnement HDFS | 2 |
    """
    labels = {
        "fr": {
            "learning_outcomes": "Acquis d'apprentissage",
            "level": "Niveau d'approfondissement (*)",
            "bloom_note": "*\\* (1 : Mémoriser, 2 : Comprendre, 3 : Appliquer, "
                         "4 : Analyser, 5 : Évaluer, 6 : Créer)*"
        },
        "en": {
            "learning_outcomes": "Learning Outcomes",
            "level": "Level (*)",
            "bloom_note": "*\\* (1: Remember, 2: Understand, 3: Apply, "
                         "4: Analyze, 5: Evaluate, 6: Create)*"
        }
    }
    lbl = labels.get(language, labels["fr"])
    headers = [lbl["learning_outcomes"], lbl["level"]]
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
    lines.append(lbl["bloom_note"])
    return "\n".join(lines)


def format_chapters(chapters: List[Dict], language: str = "fr") -> str:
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
    labels = {
        "fr": {
            "session": "Séance",
            "chapter": "Chapitre",
            "no_objectives": "Aucun objectif extrait.",
            "detailed_content": "Contenu détaillé :",
            "situation": "Situation(s) d'apprentissage",
            "duration": "Durée",
            "output": "Rendu(s)",
            "no_chapters": "Aucun chapitre extrait."
        },
        "en": {
            "session": "Session",
            "chapter": "Chapter",
            "no_objectives": "No objectives extracted.",
            "detailed_content": "Detailed Content:",
            "situation": "Learning Situation(s)",
            "duration": "Duration",
            "output": "Output(s)",
            "no_chapters": "No chapters extracted."
        }
    }
    lbl = labels.get(language, labels["fr"])

    if not chapters:
        return f"*{lbl['no_chapters']}*"

    lines: List[str] = []
    for i, ch in enumerate(chapters, 1):
        seance_num = str(i)
        title_raw = ch.get("title", "")
        # Nettoyer le préfixe "Chapitre X :" du titre pour éviter la répétition
        clean_title = re.sub(r"^(?:[Cc]hapitre|[Cc]hap|[Cc]h|[Cc]hapter)\s*\d*[\s:\-]*", "", title_raw).strip()
        if not clean_title:
            clean_title = title_raw.strip()

        header_text = f"{lbl['session']} {seance_num} – {lbl['chapter']} {seance_num}" + (f" : {clean_title}" if clean_title else "")
        lines.append(f"### {header_text}")
        lines.append("")

        for obj in ch.get("objectives", []):
            lines.append(f"  - {obj}")

        if not ch.get("objectives"):
            lines.append(f"  *{lbl['no_objectives']}*")

        content_points = ch.get("content_points", [])
        if content_points:
            lines.append("")
            lines.append(f"**{lbl['detailed_content']}**")
            for point in content_points:
                lines.append(f"  - {point}")

        lines.append("")
        lines.append(f"| **{lbl['situation']}** | {ch.get('situation', '')} |")
        lines.append("|---|---|")
        lines.append(f"| **{lbl['duration']}** | {ch.get('duree', '')} |")
        lines.append(f"| **{lbl['output']}** | {ch.get('rendu', '')} |")
        lines.append("")

    return "\n".join(lines)


def format_evaluation_table(entries: List[Dict], language: str = "fr") -> str:
    """
    Formate le tableau d'évaluation croisée (compétences × modes).

    Exemple de sortie :
        | Compétence | Oral | Written | TP | ... |
        |---|---|---|---|---|
        | Définir Big Data | | X | | X | |
    """
    labels = {
        "fr": {
            "competence": "Compétence",
            "no_eval": "Tableau d'évaluation non généré."
        },
        "en": {
            "competence": "Competence",
            "no_eval": "Evaluation table not generated."
        }
    }
    lbl = labels.get(language, labels["fr"])

    if not entries:
        return f"*{lbl['no_eval']}*"

    header = f"| {lbl['competence']} | " + " | ".join(EVAL_TYPES) + " |"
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


def format_references(refs: List[str], language: str = "fr") -> str:
    """Formate les références bibliographiques."""
    labels = {
        "fr": {
            "references": "Références bibliographiques",
            "no_refs": "Aucune référence bibliographique explicitement mentionnée"
        },
        "en": {
            "references": "Bibliographic References",
            "no_refs": "No bibliographic references explicitly mentioned"
        }
    }
    lbl = labels.get(language, labels["fr"])

    if not refs or any("aucune" in r.lower() and "référence" in r.lower() and "explicitement" in r.lower() for r in refs):
        return lbl["no_refs"]

    lines = [f"| {lbl['references']} |", "|---|"]
    for ref in refs:
        lines.append(f"| {ref} |")
    return "\n".join(lines)



# ═══════════════════════════════════════════════════════════════════════════════
# ASSEMBLEUR PRINCIPAL — fiche module complète
# ═══════════════════════════════════════════════════════════════════════════════

def format_fiche_module(fiche_data: Dict, language: str = "fr") -> str:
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
    labels = {
        "fr": {
            "last_update": "Dernière mise à jour :",
            "code": "Code",
            "responsable": "Responsable Module :",
            "enseignants": "Enseignants – Intervenants :",
            "unite_pedagogique": "Unité pédagogique :",
            "unite_enseignement": "Unité d'enseignement :",
            "prerequis": "Prérequis :",
            "niveaux_options": "Niveaux et Options :",
            "objective_title": "Objectif du module",
            "not_generated": "*Non généré.*",
            "evaluation_mode_title": "Mode d'évaluation",
            "average_text": "La moyenne de ce module est calculée comme suit :",
            "average_label": "Moyenne",
            "continuous_assessment": "contrôle continu",
            "exam": "Examen",
            "assessment_note": "La note du contrôle continu est la moyenne des travaux pratiques présentiels et les travaux individuels non présentiels (Homework) et les workshops pratiques à la fin de chaque période.",
            "learning_outcomes_title": "Acquis d'apprentissage",
            "lo_text": "À la validation de ce module l'étudiant sera capable de :",
            "detailed_content_title": "Contenu détaillé",
            "parse_failed": "Note : format des chapitres non reconnu — sortie brute LLM ci-dessous.",
            "evaluation_title": "Évaluation",
            "references_title": "Références"
        },
        "en": {
            "last_update": "Last Update:",
            "code": "Code",
            "responsable": "Module Manager:",
            "enseignants": "Teachers – Instructors:",
            "unite_pedagogique": "Pedagogical Unit:",
            "unite_enseignement": "Teaching Unit:",
            "prerequis": "Prerequisites:",
            "niveaux_options": "Levels and Options:",
            "objective_title": "Module Objective",
            "not_generated": "*Not generated.*",
            "evaluation_mode_title": "Evaluation Mode",
            "average_text": "The average for this module is calculated as follows:",
            "average_label": "Average",
            "continuous_assessment": "Continuous Assessment",
            "exam": "Exam",
            "assessment_note": "The continuous assessment grade is the average of in‑class practical work and individual non‑class work (Homework) and practical workshops at the end of each period.",
            "learning_outcomes_title": "Learning Outcomes",
            "lo_text": "Upon completion of this module, the student will be able to:",
            "detailed_content_title": "Detailed Content",
            "parse_failed": "Note: chapter format not recognized — raw LLM output below.",
            "evaluation_title": "Evaluation",
            "references_title": "References"
        }
    }
    lbl = labels.get(language, labels["fr"])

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
        f"**{lbl['last_update']}** {meta.get('last_update', '')}",
        "",
        "| Code | HE | HNE | ECTS |",
        "|---|---|---|---|",
        f"| {module_code} | {meta.get('he', '')} | {meta.get('hne', '')} | {meta.get('ects', '')} |",
        "",
        f"**{lbl['responsable']}** {meta.get('responsable', '')}",
        "",
        f"**{lbl['enseignants']}** {meta.get('enseignants', '')}",
        "",
        f"**{lbl['unite_pedagogique']}** {meta.get('unite_pedagogique', '')}",
        "",
        f"**{lbl['unite_enseignement']}** {meta.get('unite_enseignement', '')}",
        "",
        f"**{lbl['prerequis']}** {meta.get('prerequis', '')}",
        "",
        f"**{lbl['niveaux_options']}** {meta.get('niveaux', '')}",
        "",
        "---",
    ]

    # ── 2. OBJECTIF DU MODULE ─────────────────────────────────────────────────
    lines += [
        "",
        f"## {lbl['objective_title']}",
        "",
        fiche_data.get("objective", lbl['not_generated']),
        "",
        "---",
    ]

    # ── 3. MODE D'ÉVALUATION ──────────────────────────────────────────────────
    lines += [
        "",
        f"## {lbl['evaluation_mode_title']}",
        "",
        lbl['average_text'],
        "",
        f"> **{lbl['average_label']} ({module_code}) = {lbl['continuous_assessment']} × 40% + {lbl['exam']} × 60%**",
        "",
        lbl['assessment_note'],
        "",
        "---",
    ]

    # ── 4. ACQUIS D'APPRENTISSAGE ─────────────────────────────────────────────
    lines += [
        "",
        f"## {lbl['learning_outcomes_title']}",
        "",
        lbl['lo_text'],
        "",
        format_aa_table(classified, language=language),
        "",
        "---",
    ]

    # ── 5. CONTENU DÉTAILLÉ ───────────────────────────────────────────────────
    lines += [
        "",
        f"## {lbl['detailed_content_title']}",
        "",
    ]
    if chapters:
        lines.append(format_chapters(chapters, language=language))
    else:
        # Fallback : afficher le brut si le parsing a échoué
        lines += [
            f"*{lbl['parse_failed']}*",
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
        f"## {lbl['evaluation_title']}",
        "",
        format_evaluation_table(eval_entries, language=language),
        "",
        "---",
    ]

    # ── 7. RÉFÉRENCES ─────────────────────────────────────────────────────────
    lines += [
        "",
        f"## {lbl['references_title']}",
        "",
        format_references(refs, language=language),
        "",
    ]

    return "\n".join(lines)
