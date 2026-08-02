
"""
Service de traduction pédagogique FR → EN pour fiches modules Markdown.

Fonctionnalités :
  1. Charge le prompt de traduction depuis prompts/translate.txt
  2. Appelle Ollama pour effectuer la traduction
  3. Valide que la structure Markdown est préservée (titres, tableaux, codes AA, etc.)
  4. Corrige les écarts éventuels (verbes de Bloom non standard, codes perdus, etc.)
"""

import re
import json
from pathlib import Path
from typing import Dict, List, Tuple, Optional

from .ollama_service import ask_ollama


# ═══════════════════════════════════════════════════════════════════════════════
# CORRESPONDANCES OFFICIELLES VERBES DE BLOOM FR → EN
# ═══════════════════════════════════════════════════════════════════════════════
BLOOM_VERBS_MAP: Dict[str, str] = {
    "définir": "define", "identifier": "identify", "nommer": "name",
    "citer": "cite", "rappeler": "recall", "énumérer": "list",
    "reconnaître": "recognize", "reconnaitre": "recognize",
    "expliquer": "explain", "décrire": "describe", "résumer": "summarize",
    "resumer": "summarize", "illustrer": "illustrate", "classer": "classify",
    "comparer": "compare", "distinguer": "distinguish",
    "appliquer": "apply", "utiliser": "use", "exécuter": "execute",
    "executer": "execute", "implémenter": "implement", "implementer": "implement",
    "calculer": "calculate", "démontrer": "demonstrate", "demontrer": "demonstrate",
    "manipuler": "manipulate",
    "analyser": "analyze", "différencier": "differentiate",
    "differencier": "differentiate", "examiner": "examine", "organiser": "organize",
    "contraster": "contrast", "décomposer": "decompose", "decomposer": "decompose",
    "interpréter": "interpret", "interpreter": "interpret",
    "évaluer": "evaluate", "evaluer": "evaluate", "justifier": "justify",
    "critiquer": "critique", "argumenter": "argue",
    "valider": "validate", "juger": "judge",
    "concevoir": "design", "créer": "create", "creer": "create",
    "développer": "develop", "developper": "develop", "planifier": "plan",
    "élaborer": "elaborate", "elaborer": "elaborate", "produire": "produce",
    "proposer": "propose", "découvrir": "discover", "decouvrir": "discover",
}

BLOOM_LEVELS_MAP: Dict[str, str] = {
    "Mémoriser": "Remember", "Memoriser": "Remember",
    "Comprendre": "Understand",
    "Appliquer": "Apply",
    "Analyser": "Analyze", "Analyse": "Analyze",
    "Évaluer": "Evaluate", "Evaluation": "Evaluate", "Évaluation": "Evaluate",
    "Evaluer": "Evaluate",
    "Créer": "Create", "Création": "Create", "Creation": "Create",
}

PEDAGOGICAL_TERMS_MAP: Dict[str, str] = {
    # Titre de la fiche
    "Fiche Module": "Module Sheet",
    "Fiche module": "Module Sheet",
    "Dernière mise à jour": "Last update",
    "Derniere mise a jour": "Last update",
    # En-têtes tableau métadonnées
    "Responsable Module": "Module Coordinator",
    "Responsable module": "Module Coordinator",
    "Enseignants – Intervenants": "Instructors – Contributors",
    "Enseignants - Intervenants": "Instructors – Contributors",
    "Enseignants — Intervenants": "Instructors – Contributors",
    "Unité pédagogique": "Pedagogical Unit",
    "Unite pedagogique": "Pedagogical Unit",
    "Unité d'enseignement": "Teaching Unit",
    "Unite d'enseignement": "Teaching Unit",
    "Prérequis": "Prerequisites",
    "Prerequis": "Prerequisites",
    "Niveaux et Options": "Levels and Options",
    # Sections principales
    "Objectif du module": "Module Objective",
    "Mode d'évaluation": "Assessment Mode",
    "Mode d'evaluation": "Assessment Mode",
    "Acquis d'apprentissage": "Learning Outcomes",
    "Titre": "Title",
    "Niveau d'approfondissement": "Level of Proficiency",
    "Contenu détaillé": "Detailed Content",
    "Contenu detaille": "Detailed Content",
    # Phrases intro sections
    "À la validation de ce module l'étudiant sera capable de": "Upon successful completion of this module, the student will be able to",
    "A la validation de ce module l'etudiant sera capable de": "Upon successful completion of this module, the student will be able to",
    "À la fin de ce module, l'apprenant sera capable de": "By the end of this module, the learner will be able to",
    "La moyenne de ce module est calculée comme suit": "The grade for this module is calculated as follows",
    "La moyenne de ce module est calculee comme suit": "The grade for this module is calculated as follows",
    # Séances / Sessions
    "Séance": "Session",
    "Seance": "Session",
    "Chapitre": "Chapter",
    # Détails séance
    "Situation(s) d'apprentissage": "Learning Situation(s)",
    "Situation d'apprentissage": "Learning Situation",
    "Situations d'apprentissage": "Learning Situations",
    "Cours intégré": "Integrated Lecture",
    "Cours integre": "Integrated Lecture",
    "Travaux pratiques": "Practical Work",
    "Durée": "Duration",
    "Duree": "Duration",
    "Non spécifiée": "Not specified",
    "Non specifiee": "Not specified",
    "Non spécifié": "Not specified",
    "Non specifie": "Not specified",
    "Rendu(s)": "Deliverable(s)",
    "Rendus": "Deliverables",
    "Rendu": "Deliverable",
    # Tableau évaluation
    "Évaluation": "Assessment",
    "Evaluation": "Assessment",
    "Compétence": "Competency",
    "Competence": "Competency",
    # Contrôle
    "contrôle continu": "continuous assessment",
    "controle continu": "continuous assessment",
    "Examen": "Final Exam",
    "TP": "Lab Work",
    # Références
    "Références bibliographiques": "References",
    "References bibliographiques": "References",
    "Aucune référence bibliographique explicitement mentionnée": "No explicitly mentioned bibliographic references",
    "Aucun chapitre extrait": "No chapters extracted",
    "Tableau d'évaluation non généré": "Assessment table not generated",
}


def _load_translate_prompt() -> str:
    """Charge le template de prompt de traduction depuis prompts/translate.txt."""
    prompt_path = Path(__file__).resolve().parent.parent / "prompts" / "translate.txt"
    if not prompt_path.exists():
        raise FileNotFoundError(
            f"Prompt de traduction introuvable : {prompt_path}. "
            "Vérifiez que le fichier prompts/translate.txt existe."
        )
    return prompt_path.read_text(encoding="utf-8")


# ═══════════════════════════════════════════════════════════════════════════════
# VALIDATEURS — Vérifient que la structure Markdown est préservée
# ═══════════════════════════════════════════════════════════════════════════════

def _extract_signatures(md: str) -> Dict:
    """
    Extrait des 'signatures' structurelles d'un document Markdown.
    Ces signatures servent à comparer l'entrée et la sortie de traduction
    pour s'assurer que la structure est identique.
    """
    # Signatures FICHE MODULE ESPRIT (détéction auto des blocs structurels clés)
    aa_matches = re.findall(r"^\|\s*(AA\d+|INF[A-Z0-9\-]+|BI-\d+|MS-\d+)\s*\|", md, re.MULTILINE)
    seance_matches = re.findall(r"^###\s+(?:S[eé]ance|Session)\s+\d+", md, re.IGNORECASE | re.MULTILINE)
    # Compter le nombre de colonnes max dans un tableau commençant par Compétence / Competency
    eval_cols = 0
    m_eval = re.search(r"^\|\s*(?:Compétence|Competency|Competence)\s*\|", md, re.IGNORECASE | re.MULTILINE)
    if m_eval:
        eval_cols = md[m_eval.start():md.find("\n", m_eval.start())].count("|") - 1

    return {
        "headings": re.findall(r"^(#{1,6})\s+", md, re.MULTILINE),
        "table_seps": len(re.findall(r"^\|[\s\-:]+\|[\s\-:|]*\|$", md, re.MULTILINE)),
        "table_rows": len(re.findall(r"^\|.*\|.*\|$", md, re.MULTILINE)),
        "bullet_items": len(re.findall(r"^\s*[-*•]\s+", md, re.MULTILINE)),
        "numbered_items": len(re.findall(r"^\s*\d+[\.\)]\s+", md, re.MULTILINE)),
        "code_refs": sorted(set(re.findall(r"\b(?:AA|INF|GL|CODE|UE|UP)[A-Z]*-?\d*\b", md))),
        "aa_codes": sorted(aa_matches),
        "sessions_count": len(seance_matches),
        "eval_table_cols": eval_cols,
        "empty_lines": md.count("\n\n"),
        "separators": len(re.findall(r"^---\s*$", md, re.MULTILINE)),
        "code_blocks": len(re.findall(r"^```", md, re.MULTILINE)) // 2,
        "total_lines": md.count("\n"),
        "line_types": [_classify_markdown_line(line) for line in md.splitlines()],
    }


def validate_structure_preserved(
    original: str, translated: str
) -> Tuple[bool, List[str]]:
    """
    Vérifie que la structure Markdown du document traduit est identique
    à celle du document original.

    Returns:
        (OK, liste_d_avertissements)
    """
    sig_orig = _extract_signatures(original)
    sig_trans = _extract_signatures(translated)
    warnings: List[str] = []

    if sig_orig["headings"] != sig_trans["headings"]:
        warnings.append(
            f"Titres Markdown modifiés : {sig_orig['headings']} → {sig_trans['headings']}"
        )

    if sig_orig["table_seps"] != sig_trans["table_seps"]:
        warnings.append(
            f"Nombre de séparateurs de tableau : orig={sig_orig['table_seps']} vs trad={sig_trans['table_seps']}"
        )

    if sig_orig["separators"] != sig_trans["separators"]:
        warnings.append(
            f"Nombre de séparateurs '---' : orig={sig_orig['separators']} vs trad={sig_trans['separators']}"
        )

    if sig_orig["line_types"] != sig_trans["line_types"]:
        warnings.append(
            "Séquence des types de lignes Markdown modifiée : la structure doit rester identique."
        )

    if sig_orig["bullet_items"] != sig_trans["bullet_items"]:
        warnings.append(
            f"Nombre d'items à puces : orig={sig_orig['bullet_items']} vs trad={sig_trans['bullet_items']}"
        )

    if abs(sig_orig["table_rows"] - sig_trans["table_rows"]) > 2:
        warnings.append(
            f"Écart de lignes de tableaux important : orig={sig_orig['table_rows']} vs trad={sig_trans['table_rows']}"
        )

    missing_codes = [c for c in sig_orig["code_refs"] if c not in translated]
    if missing_codes:
        warnings.append(f"Codes manquants dans la traduction : {missing_codes}")

    # ── Validations FICHE MODULE ESPRIT ──────────────────────────────────
    if sig_orig.get("aa_codes"):
        if sig_orig["aa_codes"] != sig_trans.get("aa_codes", []):
            warnings.append(
                f"Liste codes AA non identique : orig={sig_orig['aa_codes']} → trad={sig_trans.get('aa_codes')}"
            )
    if sig_orig.get("sessions_count", 0) > 0:
        if sig_orig["sessions_count"] != sig_trans.get("sessions_count", 0):
            warnings.append(
                f"Nb blocs ### Séance modifié : orig={sig_orig['sessions_count']} → trad={sig_trans.get('sessions_count')}"
            )
    if sig_orig.get("eval_table_cols", 0) > 0:
        if sig_orig["eval_table_cols"] != sig_trans.get("eval_table_cols", 0):
            warnings.append(
                f"Nb colonnes tableau Évaluation : orig={sig_orig['eval_table_cols']} → trad={sig_trans.get('eval_table_cols')}"
            )

    return (len(warnings) == 0, warnings)


# ═══════════════════════════════════════════════════════════════════════════════
# POST-TRAITEMENTS — Correction des écarts après traduction LLM
# ═══════════════════════════════════════════════════════════════════════════════

def _translate_heading_text(text: str) -> str:
    """Traduit les titres de section de l'original vers l'anglais standard."""
    translated = text.strip()
    for fr, en in PEDAGOGICAL_TERMS_MAP.items():
        pattern = re.compile(r"(?<![A-Za-zÀ-ÿ])" + re.escape(fr) + r"(?![A-Za-zÀ-ÿ])", re.IGNORECASE)
        translated = pattern.sub(lambda m: _match_case(m.group(0), en), translated)

    translated = translated.replace("—", "–")
    translated = re.sub(r"\bSéance\b", "Session", translated, flags=re.IGNORECASE)
    translated = re.sub(r"\bChapitre\b", "Chapter", translated, flags=re.IGNORECASE)
    return translated


def _ensure_heading_levels(original: str, translated: str) -> str:
    """
    Applique les niveaux de titres (#..####) de l'original sur la traduction
    par appariement direct par ORDRE d'apparition.
    Si N titres dans l'original et M titres dans la traduction :
      - Si N == M : on remplace simplement les niveaux
      - Si N > M : on ajoute les titres manquants sous forme de lignes
        provenant de la traduction la plus proche (consommation des lignes
        non-titres intercalaires)
      - Si N < M : les titres supplémentaires de la traduction sont
        laissés au niveau obtenu par l'LLM.
    """
    heading_pattern = re.compile(r"^(#{1,6})\s+(.*)$")

    orig_headings: List[Tuple[str, str]] = []
    for line in original.split("\n"):
        m = heading_pattern.match(line)
        if m:
            orig_headings.append((m.group(1), m.group(2).strip()))

    trans_lines = translated.split("\n")
    trans_heading_indices: List[int] = [
        i for i, line in enumerate(trans_lines)
        if heading_pattern.match(line)
    ]

    n_orig = len(orig_headings)
    n_trans = len(trans_heading_indices)
    if n_trans == 0:
        return translated

    apply_count = min(n_orig, n_trans)
    for i in range(apply_count):
        t_line_i = trans_heading_indices[i]
        m = heading_pattern.match(trans_lines[t_line_i])
        if m:
            expected_title = _translate_heading_text(orig_headings[i][1])
            trans_lines[t_line_i] = f"{orig_headings[i][0]} {expected_title}"

    # Si la traduction a moins de titres que l'original, insérer les titres manquants.
    if n_orig > n_trans:
        insertion_point = trans_heading_indices[-1] + 1
        for j in range(n_trans, n_orig):
            expected_title = _translate_heading_text(orig_headings[j][1])
            trans_lines.insert(insertion_point, f"{orig_headings[j][0]} {expected_title}")
            insertion_point += 1

    return "\n".join(trans_lines)


def _restore_separators_and_counts(original: str, translated: str) -> str:
    """
    Vérifie et rétablit le nombre de séparateurs Markdown `---`,
    de tableaux, et autres délimiteurs structurels entre l'original
    et la traduction. Si la traduction en manque, on ajoute une ligne
    `---` à la fin ou on utilise une heuristique de positionnement.
    """
    sep_count_orig = len(re.findall(r"^---\s*$", original, re.MULTILINE))
    sep_count_trans = len(re.findall(r"^---\s*$", translated, re.MULTILINE))

    if sep_count_trans < sep_count_orig:
        missing = sep_count_orig - sep_count_trans
        lines = translated.rstrip().split("\n")
        for _ in range(missing):
            lines.append("")
            lines.append("---")
        translated = "\n".join(lines)

    return translated


def _restore_missing_codes(original: str, translated: str) -> str:
    """
    Réinjecte dans la traduction les codes alphanumériques (AA1, INFABD-01, etc.)
    qui auraient été perdus ou modifiés par le LLM.

    Appariement par position de tableau : le i-ème code du tableau N
    de l'original est remis dans la i-ème ligne du même tableau traduit.
    """
    code_pattern = re.compile(r"\b(?:AA|INF|GL|CODE|UE|UP)[A-Z]*-?\d*\b")
    orig_codes = set(code_pattern.findall(original))
    trans_codes = set(code_pattern.findall(translated))

    missing = orig_codes - trans_codes
    if not missing:
        return translated

    orig_tables = _extract_tables(original)
    trans_tables = list(_extract_tables_match(translated))

    for code in missing:
        for (t_start, t_rows) in orig_tables:
            found_in_table = False
            row_idx = -1
            col_idx = -1
            for r_i, row in enumerate(t_rows):
                for c_i, cell in enumerate(row):
                    if code in cell:
                        row_idx = r_i
                        col_idx = c_i
                        found_in_table = True
                        break
                if found_in_table:
                    break
            if not found_in_table:
                continue

            for (t_start_t, t_rows_t) in trans_tables:
                if row_idx < len(t_rows_t) and col_idx < len(t_rows_t[row_idx]):
                    cell_t = t_rows_t[row_idx][col_idx]
                    if code_pattern.search(cell_t):
                        continue
                    new_cell = f"{code} {cell_t}".strip()
                    t_rows_t[row_idx][col_idx] = new_cell
                    _rewrite_table_in_place(translated, t_start_t, t_rows_t)
                    translated = _rewrite_table_in_place_str(
                        translated, t_start_t, t_rows_t
                    )
                    break

    missing2 = orig_codes - set(code_pattern.findall(translated))
    if missing2:
        for code in list(missing2):
            m = re.search(r"(^|\n)\s*\|[^|\n]*" + re.escape(code) + r"[^|\n]*\|.*\n",
                          "\n" + original + "\n")
            if m:
                row_orig = m.group(0).strip()
                next_code_in_row = False
                cells_orig = [c.strip() for c in row_orig.strip("|").split("|")]
                for tm in re.finditer(
                    r"((?:^|\n)\s*\|[^|\n]+\|[^|\n]*(?:\|\s*)+\n)",
                    "\n" + translated + "\n"
                ):
                    row_trans = tm.group(1).strip()
                    cells_trans = [c.strip() for c in row_trans.strip("|").split("|")]
                    if len(cells_trans) == len(cells_orig):
                        common = sum(
                            1 for (a, b) in zip(cells_orig, cells_trans)
                            if a.lower() == b.lower()
                            or (re.sub(r"[^a-z0-9]", "", a.lower())
                                == re.sub(r"[^a-z0-9]", "", b.lower()))
                        )
                        if common >= 1 and not code_pattern.search(row_trans):
                            replacement = "| " + " | ".join(
                                f"{code} {c}".strip()
                                if i == 0 and not code_pattern.search(c)
                                else c for i, c in enumerate(cells_trans)
                            ) + " |"
                            start, end = tm.span(1)
                            translated = (
                                translated[:start] + replacement + translated[end:]
                            )
                            missing2 = orig_codes - set(code_pattern.findall(translated))
                            if code not in missing2:
                                break
    return translated


def _extract_tables(md: str):
    """
    Retourne les emplacements et lignes (décomposées en cellules) des
    tableaux Markdown d'un document.
    """
    lines = md.split("\n")
    tables = []
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        if _is_table_row(line) and _is_table_sep(lines[i+1] if i+1 < len(lines) else ""):
            start = i
            rows = [[c.strip() for c in line.strip("|").split("|")]]
            i += 1
            while i < len(lines) and _is_table_row(lines[i]):
                rows.append([c.strip() for c in lines[i].strip("|").split("|")])
                i += 1
            tables.append((start, rows))
        else:
            i += 1
    return tables


def _extract_tables_match(md: str):
    lines = md.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        if _is_table_row(line) and (
            i+1 < len(lines) and _is_table_sep(lines[i+1])
        ):
            start = i
            rows = [[c.strip() for c in line.strip("|").split("|")]]
            i += 1
            while i < len(lines) and _is_table_row(lines[i]):
                rows.append([c.strip() for c in lines[i].strip("|").split("|")])
                i += 1
            yield (start, rows)
        else:
            i += 1


def _is_table_row(line: str) -> bool:
    s = line.strip()
    if not s.startswith("|") or not s.endswith("|"):
        return False
    return s.count("|") >= 2


def _is_table_sep(line: str) -> bool:
    s = line.strip()
    return bool(re.match(r"^\|[\s\-:|]+\|$", s))


def _rewrite_table_in_place(*a, **kw):
    return None


def _rewrite_table_in_place_str(translated: str, start_line: int, new_rows: List[List[str]]) -> str:
    lines = translated.split("\n")
    i = start_line
    new_lines_out: List[str] = []
    new_lines_out.extend(lines[:start_line])
    for r, row in enumerate(new_rows):
        if r == 1 and _is_table_sep(lines[start_line + 1] if start_line+1 < len(lines) else ""):
            new_lines_out.append(lines[start_line + 1])
            continue
        new_lines_out.append("| " + " | ".join(row) + " |")
    i2 = start_line
    while i2 < len(lines) and _is_table_row(lines[i2]):
        i2 += 1
    new_lines_out.extend(lines[i2:])
    return "\n".join(new_lines_out)


def _apply_bloom_verbs(translated: str) -> str:
    """
    Vérifie et corrige les verbes de Bloom dans la traduction pour garantir
    l'utilisation des équivalents officiels.
    """
    for fr, en in BLOOM_VERBS_MAP.items():
        pattern = re.compile(r"\b" + re.escape(fr) + r"\b", re.IGNORECASE)
        translated = pattern.sub(lambda m: _match_case(m.group(0), en), translated)

    for fr, en in BLOOM_LEVELS_MAP.items():
        pattern = re.compile(r"(?<!\w)" + re.escape(fr) + r"(?!\w)", re.IGNORECASE)
        translated = pattern.sub(lambda m: _match_case(m.group(0), en), translated)

    for fr, en in PEDAGOGICAL_TERMS_MAP.items():
        pattern = re.compile(r"(?<![A-Za-zÀ-ÿ])" + re.escape(fr) + r"(?![A-Za-zÀ-ÿ])", re.IGNORECASE)
        translated = pattern.sub(lambda m: _match_case(m.group(0), en), translated)

    return translated


def _match_case(source: str, target: str) -> str:
    """Applique la casse de 'source' sur 'target' (1er caractère)."""
    if not source or not target:
        return target
    if source[0].isupper():
        return target[0].upper() + target[1:]
    return target[0].lower() + target[1:]


def _restore_table_rows(original: str, translated: str) -> str:
    """
    Vérifie et s'assure que les tableaux dans la traduction conservent le même nombre de colonnes
    que dans l'original, sans jamais corrompre les lignes de texte environnantes.
    """
    orig_tables = _extract_tables(original)
    trans_tables = list(_extract_tables_match(translated))

    if not orig_tables or not trans_tables:
        return translated

    if len(orig_tables) == len(trans_tables):
        for (start_orig, orig_rows), (start_trans, trans_rows) in zip(orig_tables, trans_tables):
            if not orig_rows or not trans_rows:
                continue
            expected_cols = max(len(r) for r in orig_rows)
            modified = False
            for r_idx, row in enumerate(trans_rows):
                if len(row) < expected_cols:
                    trans_rows[r_idx] = row + [""] * (expected_cols - len(row))
                    modified = True
                elif len(row) > expected_cols and expected_cols > 0:
                    trans_rows[r_idx] = row[:expected_cols]
                    modified = True
            if modified:
                translated = _rewrite_table_in_place_str(translated, start_trans, trans_rows)
                trans_tables = list(_extract_tables_match(translated))

    return translated


def _is_header_label_line(line: str) -> bool:
    text = line.strip().lower()
    labels = [
        "code", "he", "hne", "ects",
        "module coordinator", "responsable module", "manager teachers",
        "teachers – instructors", "instructors – contributors",
        "pedagogical unit", "teaching unit", "prerequisites", "levels and options",
        "unité pédagogique", "unite pedagogique", "unité d'enseignement", "unite d'enseignement",
        "prérequis", "prerequis",
    ]
    return any(label in text for label in labels)


def _looks_like_broken_header_block(lines: list[str]) -> bool:
    sample = "\n".join(lines[:20]).lower()
    tokens = ["code", "he", "hne", "ects", "responsable", "enseignants", "teachers", "instructors", "pedagogical unit", "teaching unit", "prerequisites", "levels and options"]
    found = sum(1 for token in tokens if token in sample)
    return found >= 5


def _is_fiche_module_document(text: str) -> bool:
    return bool(re.search(r"^#\s*fiche module\b", text, re.I))


def _is_last_update_line(line: str) -> bool:
    s = line.strip().lower()
    s = re.sub(r"\s+", " ", s)
    return s.startswith("last update") or s.startswith("dernière mise à jour") or s.startswith("derniere mise a jour")


def _normalize_last_update_line(line: str) -> str:
    if not line:
        return ""
    clean_line = line.strip()
    if clean_line.startswith("#"):
        clean_line = clean_line.lstrip("#").strip()
    match = re.search(
        r"(last update|dernière mise à jour|derniere mise a jour)\s*[:\u00a0-]*\s*(.*)$",
        clean_line,
        re.I,
    )
    if match:
        return f"Last update: {match.group(2).strip()}".strip()
    return clean_line


def _split_title_and_last_update(line: str) -> tuple[str, str]:
    if not line or not line.strip().startswith("#"):
        return line.strip(), ""
    clean_line = line.strip().lstrip("#").strip()
    for marker in ["last update", "dernière mise à jour", "derniere mise a jour"]:
        idx = clean_line.lower().find(marker)
        if idx != -1:
            title_part = clean_line[:idx].strip()
            update_part = clean_line[idx:]
            return title_part, _normalize_last_update_line(update_part)
    return clean_line, ""


def _find_last_update_line(text: str) -> str:
    for line in text.splitlines():
        if not line.strip():
            continue
        if _is_last_update_line(line) or "last update" in line.lower() or "dernière mise à jour" in line.lower() or "derniere mise a jour" in line.lower():
            return _normalize_last_update_line(line)
    return ""


def _translate_last_update_line(original_line: str) -> str:
    if not original_line:
        return ""
    line = original_line.strip()
    m = re.match(r"^\s*(.*?)\s*(?:[:\u00a0]\s*)(.*)$", line)
    if m:
        label = m.group(1).strip()
        value = m.group(2).strip()
    else:
        label = line
        value = ""
    if _is_last_update_line(label):
        return f"Last update: {value}".strip()
    return original_line.strip()


def _is_header_table_line(line: str) -> bool:
    stripped = line.strip()
    return stripped.startswith("|") and stripped.count("|") >= 3


def _extract_header_block(text: str) -> tuple[list[str], int]:
    lines = text.splitlines()
    if not lines or not _is_fiche_module_document(lines[0]):
        return [], 0

    header_lines: list[str] = []
    idx = 0
    while idx < len(lines):
        line = lines[idx]
        header_lines.append(line)
        idx += 1

        if idx == 1:
            continue
        if not line.strip():
            continue
        if _is_last_update_line(line):
            continue
        if _is_header_table_line(line) or _is_table_sep(line):
            continue
        if line.startswith("## ") or line.startswith("### "):
            if not _is_header_label_line(line.lstrip("# ")):
                header_lines.pop()
                idx -= 1
                break
            continue
        if _looks_like_broken_header_block([line]):
            continue
        break

    return header_lines, idx


def _translate_header_block_line(line: str) -> str:
    if not line.strip():
        return line
    if _is_last_update_line(line):
        return _translate_last_update_line(line)
    if line.startswith("#"):
        return _translate_heading_text(line)
    if _is_header_table_line(line):
        if _is_table_sep(line):
            return line
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        translated_cells: list[str] = []
        for cell in cells:
            if not cell:
                translated_cells.append("")
                continue
            exact_match = next(
                (en for fr, en in PEDAGOGICAL_TERMS_MAP.items() if fr.lower() == cell.lower()),
                None,
            )
            if exact_match:
                translated_cells.append(exact_match)
                continue
            translated_cells.append(_apply_bloom_verbs(cell))
        return "| " + " | ".join(translated_cells) + " |"
    return _apply_bloom_verbs(line)


def _extract_translated_footer(translated: str) -> str:
    lines = translated.splitlines()
    idx = 0
    while idx < len(lines):
        line = lines[idx]
        if idx == 0 and line.startswith("# "):
            idx += 1
            continue
        if not line.strip():
            idx += 1
            continue
        if _is_last_update_line(line) or _is_header_table_line(line) or _is_table_sep(line) or _is_header_label_line(line.lstrip("# ")) or _looks_like_broken_header_block([line]):
            idx += 1
            continue
        if line.startswith("## ") or line.startswith("### "):
            if not _is_header_label_line(line.lstrip("# ")):
                break
            idx += 1
            continue
        break
    return "\n".join(lines[idx:]).lstrip("\n")


def _is_image_line(line: str) -> bool:
    stripped = line.strip()
    if stripped.startswith("![") and "](" in stripped and stripped.endswith(")"):
        return True
    if "<img" in line.lower() or "<figure" in line.lower() or "<svg" in line.lower():
        return True
    return False


def _classify_markdown_line(line: str) -> str:
    if line.startswith("```"):
        return "code_fence"
    if not line.strip():
        return "blank"
    if _is_image_line(line):
        return "image"
    if re.match(r"^(#{1,6})\s+", line):
        return "heading"
    if _is_table_sep(line):
        return "table_sep"
    if _is_header_table_line(line):
        return "table_row"
    if re.match(r"^\s*[-*•]\s+", line) or re.match(r"^\s*\d+[\.\)]\s+", line):
        return "list"
    if re.match(r"^\s*>\s*", line):
        return "blockquote"
    return "paragraph"


def _is_structural_heading(text: str) -> bool:
    norm = text.lower()
    structural_tokens = [
        "fiche module",
        "mode d'évaluation",
        "mode d'evaluation",
        "évaluation",
        "evaluation",
        "objectif du module",
        "objectif du module",
        "acquis d'apprentissage",
        "contenu détaillé",
        "contenu detaille",
        "références bibliographiques",
        "références",
        "references",
        "séance",
        "seance",
        "chapitre",
        "chapter",
        "session",
    ]
    return any(token in norm for token in structural_tokens)


def _preserve_line_skeleton(original_line: str, translated_line: str) -> str:
    line_type = _classify_markdown_line(original_line)
    if line_type in ("blank", "code_fence"):
        return original_line

    if line_type == "heading":
        orig_match = re.match(r"^(#{1,6})(\s+)(.*)$", original_line)
        trans_match = re.match(r"^(#{1,6})(\s+)(.*)$", translated_line)
        if not orig_match:
            return original_line

        orig_text = orig_match.group(3)
        if orig_text.lower().startswith("fiche module"):
            if trans_match and trans_match.group(3).strip().lower().startswith("module sheet"):
                translated_text = trans_match.group(3).strip()
            else:
                translated_text = _translate_heading_text(orig_text)
        elif _is_structural_heading(orig_text):
            translated_text = _translate_heading_text(orig_text)
        elif trans_match:
            translated_text = trans_match.group(3).strip()
        else:
            translated_text = orig_text

        return f"{orig_match.group(1)}{orig_match.group(2)}{translated_text}"

    if line_type == "table_row":
        if _is_table_sep(original_line):
            return original_line
        orig_cells = [cell for cell in original_line.strip().strip("|").split("|")]
        trans_cells: list[str] = []
        if _is_header_table_line(translated_line) and not _is_table_sep(translated_line):
            trans_cells = [cell.strip() for cell in translated_line.strip().strip("|").split("|")]
        if not trans_cells:
            trans_cells = [cell.strip() for cell in orig_cells]
        if len(trans_cells) < len(orig_cells):
            trans_cells.extend([""] * (len(orig_cells) - len(trans_cells)))
        elif len(trans_cells) > len(orig_cells):
            trans_cells = trans_cells[: len(orig_cells)]
        return "| " + " | ".join(trans_cells) + " |"

    if line_type == "image":
        return original_line

    if line_type == "list":
        orig_match = re.match(r"^(\s*([-*•]|\d+[\.\)])\s+)(.*)$", original_line)
        trans_match = re.match(r"^(\s*([-*•]|\d+[\.\)])\s+)(.*)$", translated_line)
        translated_text = trans_match.group(3).strip() if trans_match else _apply_bloom_verbs(orig_match.group(3))
        return f"{orig_match.group(1)}{translated_text}"

    if line_type == "blockquote":
        orig_match = re.match(r"^(\s*>\s*)(.*)$", original_line)
        trans_match = re.match(r"^(\s*>\s*)(.*)$", translated_line)
        translated_text = trans_match.group(2).strip() if trans_match else _apply_bloom_verbs(orig_match.group(2))
        return f"{orig_match.group(1)}{translated_text}"

    if line_type == "paragraph":
        if _classify_markdown_line(translated_line) == "paragraph" and translated_line.strip():
            return translated_line
        return _apply_bloom_verbs(original_line)

    return original_line


def _find_matching_line_index(lines: list[str], start: int, desired_type: str, max_lookahead: int = 6) -> Optional[int]:
    for idx in range(start, min(len(lines), start + max_lookahead)):
        if _classify_markdown_line(lines[idx]) == desired_type:
            return idx
    return None


def _preserve_markdown_skeleton(original: str, translated: str) -> str:
    orig_lines = original.splitlines()
    trans_lines = translated.splitlines()
    result_lines: list[str] = []
    trans_idx = 0
    in_code_block = False

    for orig_line in orig_lines:
        if orig_line.startswith("```"):
            result_lines.append(orig_line)
            in_code_block = not in_code_block
            if trans_idx < len(trans_lines) and trans_lines[trans_idx].startswith("```"):
                trans_idx += 1
            continue

        if in_code_block:
            result_lines.append(orig_line)
            if trans_idx < len(trans_lines):
                trans_idx += 1
            continue

        trans_line = trans_lines[trans_idx] if trans_idx < len(trans_lines) else ""
        orig_type = _classify_markdown_line(orig_line)
        if orig_type in ("heading", "table_row", "table_sep"):
            match_idx = _find_matching_line_index(trans_lines, trans_idx, orig_type)
            if match_idx is not None:
                trans_line = trans_lines[match_idx]
                trans_idx = match_idx

        result_lines.append(_preserve_line_skeleton(orig_line, trans_line))
        if trans_idx < len(trans_lines) - 1:
            trans_idx += 1

    return "\n".join(result_lines)


def _normalize_broken_header_block(original: str, translated: str) -> str:
    """Preserve the original fiche module header layout while translating only the text labels."""
    if not _is_fiche_module_document(original):
        return translated

    original_header, _ = _extract_header_block(original)
    if not original_header:
        return translated

    translated_lines = translated.splitlines()
    header_translated: list[str] = []
    for idx, line in enumerate(original_header):
        if idx == 0 and line.startswith("#") and translated_lines:
            first_translated = translated_lines[0].strip()
            if first_translated.lower().startswith("# module sheet"):
                header_translated.append(first_translated)
                continue
        header_translated.append(_translate_header_block_line(line))

    footer = _extract_translated_footer(translated)
    if footer:
        return "\n".join(header_translated + ["", footer])
    return "\n".join(header_translated)


def _fix_pipe_count(line: str, target: int) -> str:
    """Ajuste le nombre de pipes sur une ligne de tableau."""
    current = line.count("|")
    if current == target:
        return line
    stripped = line.rstrip()
    if current < target:
        return stripped + ("|" * (target - current))
    idx = 0
    count = 0
    for i, ch in enumerate(stripped):
        if ch == "|":
            count += 1
            if count == target:
                idx = i + 1
                break
    return stripped[:idx]


def post_process_translation(original: str, translated: str) -> str:
    """
    Applique l'ensemble des corrections post-traduction pour garantir
    la préservation de la structure et la fidélité pédagogique.
    """
    result = translated.strip() + "\n" if original.endswith("\n") else translated.strip()

    result = _normalize_broken_header_block(original, result)
    result = _preserve_markdown_skeleton(original, result)
    # After skeleton preservation, apply minimal recovery for missing codes and table rows.
    result = _restore_missing_codes(original, result)
    result = _restore_table_rows(original, result)

    return result


# ═══════════════════════════════════════════════════════════════════════════════
# API PRINCIPALE
# ═══════════════════════════════════════════════════════════════════════════════

def translate_markdown(
    content: str,
    model: Optional[str] = None,
    validate: bool = True,
    max_retries: int = 2,
) -> Dict:
    """
    Traduit un document Markdown pédagogique du français vers l'anglais.

    Args:
        content:     Contenu Markdown en français
        model:       Nom du modèle Ollama (défaut: MODEL_NAME global)
        validate:    Activer la validation de structure + post-traitements
        max_retries: Nombre max de relances si la structure n'est pas conforme

    Returns:
        {
            "translated": str,     # Contenu traduit final
            "warnings":   list[str],# Avertissements structurels
            "retries":    int,      # Nombre de relances effectuées
            "valid":      bool,     # True si structure OK
        }
    """
    if not content or not content.strip():
        return {"translated": "", "warnings": ["Contenu vide"], "retries": 0, "valid": False}

    template = _load_translate_prompt()
    prompt = template.replace("{{DOCUMENT}}", content)

    translated = ""
    warnings: List[str] = []
    retries = 0
    valid = False

    while retries <= max_retries:
        try:
            raw = ask_ollama(prompt) if retries == 0 else ask_ollama(
                prompt + "\n\n[RAPPEL DES RÈGLES] Respecte OBLIGATOIREMENT la structure "
                "Markdown identique à l'entrée. Codes (AA1, etc.) et tableaux intacts."
            )
        except Exception as exc:
            warnings.append(f"Erreur appel Ollama (tentative {retries+1}): {exc}")
            retries += 1
            continue

        if validate:
            translated = post_process_translation(content, raw)
            valid, w = validate_structure_preserved(content, translated)
            warnings = w
        else:
            translated = raw
            valid, warnings = True, []

        if valid:
            break
        retries += 1

    return {
        "translated": translated,
        "warnings": warnings,
        "retries": retries,
        "valid": valid,
    }


if __name__ == "__main__":
    sample = """# Advanced BigData
**Dernière mise à jour :** Septembre 2025

| Code | HE | HNE | ECTS |
|---|---|---|---|
| INFABD-01 | 42h |  |  |

## Objectif du module
- Définir les concepts du Big Data
- Expliquer l'architecture Hadoop

---

## Acquis d'apprentissage

| Code | Acquis d'apprentissage | Niveau (*) |
|---|---|---|
| AA1 | Définir le concept Big Data | 1 |
| AA2 | Expliquer le fonctionnement HDFS | 2 |

*\\* (1 : Mémoriser, 2 : Comprendre, 3 : Appliquer, 4 : Analyser, 5 : Évaluer, 6 : Créer)*
"""
    print("Test de traduction...")
    res = translate_markdown(sample, validate=True)
    print("\n=== TRADUCTION ===")
    print(res["translated"])
    print("\n=== AVERTISSEMENTS ===", res["warnings"])
    print("Valide :", res["valid"], "| Relances :", res["retries"])
