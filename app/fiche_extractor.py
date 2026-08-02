"""
app/fiche_extractor.py
======================
Extrait les données structurées d'une fiche module pédagogique française
à partir de son texte brut (issu de document_reader.extract_text).

Sections extraites :
  - Métadonnées (nom module, code, HE/HNE/ECTS, responsable, enseignants,
                 unité péd., unité ens., prérequis, niveaux, date)
  - Objectif du module
  - Acquis d'apprentissage (liste de {code, text, level})
  - Contenu détaillé (liste de {session, title, objectives, situation, duration, output})
  - Évaluation (liste de {competence, oral, written, homework, presentation, tp, project})
  - Références bibliographiques (liste de chaînes)

Le parseur est entièrement basé sur des heuristiques regex et ne dépend
d'aucun appel LLM — il est donc rapide, déterministe et fonctionne pour
toutes les matières sans configuration.
"""

import re
from typing import Any, Dict, List, Optional, Tuple


# ═══════════════════════════════════════════════════════════════════════════════
# UTILITAIRES
# ═══════════════════════════════════════════════════════════════════════════════

def _clean(s: str) -> str:
    """Supprime les espaces multiples, les artefacts OCR courants et les retours."""
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = re.sub(r"[ \t]+", " ", s)
    s = s.replace("\u200b", "").replace("\u00a0", " ")
    return s.strip()


def _strip_lines(text: str) -> List[str]:
    """Découpe en lignes propres, retire les lignes vides et les headers OCR."""
    lines = []
    for ln in text.split("\n"):
        ln = _clean(ln)
        if not ln:
            continue
        # retirer les marqueurs OCR "[Page N]" / "[OCR Page N]"
        if re.match(r"^\[?(?:OCR\s*)?(?:Image\s*)?Page\s*\d+\]?$", ln, re.I):
            continue
        # artefacts HONORIS
        if "HONORIS UNITED UNIVERSITIES" in ln:
            continue
        lines.append(ln)
    return lines


def _join_until_section(lines: List[str], start: int, end_markers: List[str]) -> Tuple[str, int]:
    """
    Joint les lignes de `start` jusqu'à la première ligne qui correspond
    à l'un des marqueurs de section. Retourne (texte_joint, index_fin).
    """
    buf: List[str] = []
    i = start
    while i < len(lines):
        ln = lines[i]
        if any(re.search(m, ln, re.I) for m in end_markers):
            break
        buf.append(ln)
        i += 1
    return " ".join(buf).strip(), i


def _find_section(lines: List[str], patterns: List[str]) -> int:
    """Retourne l'index de la première ligne qui matche l'un des patterns."""
    for i, ln in enumerate(lines):
        for pat in patterns:
            if re.search(pat, ln, re.I):
                return i
    return -1


# ═══════════════════════════════════════════════════════════════════════════════
# EXTRACTION DES MÉTADONNÉES
# ═══════════════════════════════════════════════════════════════════════════════

_META_PATTERNS = {
    "module_name": [
        r"fiche\s+module\s*[:\-–—]\s*(.+)",
        r"module\s*[:\-–—]\s*(.+)",
    ],
    "last_update": [
        r"derni[eè]re\s+mise\s+[àa]\s+jour\s*[:\-–—]?\s*(.+)",
        r"last\s+update\s*[:\-–—]?\s*(.+)",
        r"mise\s+[àa]\s+jour\s*[:\-–—]\s*(.+)",
    ],
    "code": [
        r"(?:^|\s)code\s*[:\|]\s*([A-Z][A-Z0-9\-]{2,15})\b",
        r"\bcode\s*[:\|]\s*([A-Z][A-Z0-9\-]{2,15})\b",
    ],
    "he": [
        r"\bhe\s*[:\|]?\s*(\d+\s*[Hh]?(?:\s*\d+)?\s*[Hh]?)\b",
        r"(\d+)\s*h\s*(?:de\s+)?(?:cours|he|horaire)",
    ],
    "hne": [
        r"\bhne\s*[:\|]?\s*(\d+\s*[Hh]?)\b",
    ],
    "ects": [
        r"\bects\s*[:\|]?\s*(\d+)\b",
    ],
    "responsable": [
        r"responsable\s+(?:du\s+)?module\s*[:\|]?\s*(.+)",
        r"module\s+coordinator\s*[:\|]?\s*(.+)",
    ],
    "enseignants": [
        r"enseignants?\s*[–—\-]?\s*intervenants?\s*[:\|]?\s*(.+)",
        r"instructors?\s*[–—\-]?\s*contributors?\s*[:\|]?\s*(.+)",
        r"enseignants?\s*[:\|]\s*(.+)",
    ],
    "unite_pedagogique": [
        r"unit[eé]\s+p[eé]dagogique\s*[:\|]?\s*(.+)",
        r"pedagogical\s+unit\s*[:\|]?\s*(.+)",
    ],
    "unite_enseignement": [
        r"unit[eé]\s+d['']enseignement\s*[:\|]?\s*(.+)",
        r"teaching\s+unit\s*[:\|]?\s*(.+)",
    ],
    "prerequis": [
        r"pr[eé]requis\s*[:\|]?\s*(.+)",
        r"prerequisites?\s*[:\|]?\s*(.+)",
    ],
    "niveaux": [
        r"niveaux\s+(?:et\s+)?options\s*[:\|]?\s*(.+)",
        r"levels?\s+(?:and\s+)?options?\s*[:\|]?\s*(.+)",
    ],
}

# Valeurs qui indiquent une cellule vide à ignorer
_EMPTY_VALUES = {"—", "-", "–", "N/A", "n/a", "", " "}

# Noms de sections à ne pas capturer comme valeur de métadonnée
_SECTION_STOPWORDS = re.compile(
    r"^(objectif|mode d[''`]|acquis d[''`]|contenu d[eé]t|[eé]valuation|r[eé]f[eé]rence)",
    re.I,
)

# Labels de tableau qui peuvent apparaître comme valeur capturée par erreur
# (l'OCR place le label suivant sur la ligne juste après le label courant)
_LABEL_FALSE_VALUES = re.compile(
    r"^("
    r"enseignants?\s*[–—\-]?\s*intervenants?"
    r"|instructors?\s*[–—\-]?\s*contributors?"
    r"|unit[eé]\s+p[eé]dagogique"
    r"|pedagogical\s+unit"
    r"|unit[eé]\s+d[''`']enseignement"
    r"|teaching\s+unit"
    r"|pr[eé]requis"
    r"|prerequisites?"
    r"|niveaux\s+(?:et\s+)?options?"
    r"|levels?\s+(?:and\s+)?options?"
    r"|responsable\s+(?:du\s+)?module"
    r"|module\s+(?:manager|coordinator)"
    r"|teachers?\s*[–—\-]?\s*instructors?"
    r"|he\b|hne\b|ects\b"
    r"|acquis"          # "Acquis" seul = header OCR artefact
    r")$",
    re.I,
)


def _extract_metadata(lines: List[str]) -> Dict[str, str]:
    meta: Dict[str, str] = {k: "" for k in _META_PATTERNS}

    # Parcourir les 50 premières lignes (zone d'en-tête)
    header_zone = lines[:60]
    full_header = "\n".join(header_zone)

    for field, patterns in _META_PATTERNS.items():
        for pat in patterns:
            m = re.search(pat, full_header, re.I | re.MULTILINE)
            if m:
                val = _clean(m.group(1))
                # Rejeter si la valeur ressemble à un titre de section
                if _SECTION_STOPWORDS.search(val):
                    continue
                # Rejeter si la valeur est elle-même un label de tableau
                if _LABEL_FALSE_VALUES.match(val):
                    continue
                if val not in _EMPTY_VALUES and len(val) < 200:
                    meta[field] = val
                    break

    # Fallback module_name : première ligne significative
    if not meta["module_name"]:
        for ln in lines[:8]:
            if len(ln) > 4 and not re.match(r"^\d", ln) and "esprit" not in ln.lower():
                meta["module_name"] = ln
                break

    return meta


# ═══════════════════════════════════════════════════════════════════════════════
# EXTRACTION DE L'OBJECTIF DU MODULE
# ═══════════════════════════════════════════════════════════════════════════════

_OBJECTIVE_STARTS = [
    r"objectif\s+du\s+module",
    r"module\s+objective",
    r"objectif[s]?\s*[:\-]",
]
_NEXT_SECTION_AFTER_OBJ = [
    r"mode\s+d[''`]?[eé]valuation",
    r"assessment\s+mode",
    r"acquis\s+d[''`]?apprentissage",
    r"learning\s+outcomes?",
    r"contenu\s+d[eé]taill[eé]",
    r"[eé]valuation",
    r"r[eé]f[eé]rence",
]


def _extract_objective(lines: List[str]) -> str:
    idx = _find_section(lines, _OBJECTIVE_STARTS)
    if idx < 0:
        return ""
    # Commencer après le titre de section
    start = idx + 1
    text, _ = _join_until_section(lines, start, _NEXT_SECTION_AFTER_OBJ)
    # Retirer le titre de section s'il a été inclus
    text = re.sub(r"^objectif\s+du\s+module\s*[:\-]?\s*", "", text, flags=re.I).strip()
    return text


# ═══════════════════════════════════════════════════════════════════════════════
# EXTRACTION DES ACQUIS D'APPRENTISSAGE
# ═══════════════════════════════════════════════════════════════════════════════

_AA_SECTION_STARTS = [
    r"acquis\s+d[''`]?apprentissage",
    r"learning\s+outcomes?",
]
_AA_CODE_RE = re.compile(
    r"^(AA\d+|INF[A-Z0-9\-]+|GL[A-Z0-9\-]+|MS-\d+|BI-\d+|TICPST\d+)\b",
    re.I,
)
_AA_LEVEL_RE = re.compile(r"^([1-6])$")
_BLOOM_LEGEND_RE = re.compile(r"1\s*[:\-]\s*(m[eé]moriser|remember)", re.I)

_NEXT_SECTION_AFTER_AA = [
    r"contenu\s+d[eé]taill[eé]",
    r"detailed\s+content",
    r"s[eé]ance\s*\d+",
    r"session\s*\d+",
]


def _extract_learning_outcomes(lines: List[str]) -> List[Dict[str, str]]:
    idx = _find_section(lines, _AA_SECTION_STARTS)
    if idx < 0:
        return []

    end = _find_section(lines[idx + 1 :], _NEXT_SECTION_AFTER_AA)
    if end >= 0:
        end = idx + 1 + end
    else:
        end = min(len(lines), idx + 80)

    sub = lines[idx + 1 : end]
    outcomes: List[Dict[str, str]] = []

    i = 0
    while i < len(sub):
        ln = sub[i]
        # Ignorer la légende de Bloom
        if _BLOOM_LEGEND_RE.search(ln):
            break
        m = _AA_CODE_RE.match(ln)
        if m:
            code = m.group(1).upper()
            desc_parts: List[str] = []
            level = ""
            j = i + 1
            while j < len(sub):
                nxt = sub[j]
                # Niveau Bloom : chiffre seul
                if _AA_LEVEL_RE.match(nxt):
                    level = nxt
                    j += 1
                    break
                # Arrêt : nouveau code AA ou légende
                if _AA_CODE_RE.match(nxt) or _BLOOM_LEGEND_RE.search(nxt):
                    break
                desc_parts.append(nxt)
                j += 1
            text = " ".join(desc_parts).strip()
            # Parfois le niveau est collé en fin de texte
            if not level:
                tail = re.search(r"\s+([1-6])\s*$", text)
                if tail:
                    level = tail.group(1)
                    text = text[: tail.start()].strip()
            if text or code:
                outcomes.append({"code": code, "text": text, "level": level})
            i = j
        else:
            i += 1

    return outcomes


# ═══════════════════════════════════════════════════════════════════════════════
# EXTRACTION DU CONTENU DÉTAILLÉ (séances)
# ═══════════════════════════════════════════════════════════════════════════════

_CONTENT_SECTION_STARTS = [
    r"contenu\s+d[eé]taill[eé]",
    r"detailed\s+content",
]
_SEANCE_RE = re.compile(
    r"^(?:s[eé]ance|session)\s*(\d+)\s*[–—\-:]*\s*(.*)",
    re.I,
)
_SITUATION_RE = re.compile(
    r"^situation[s]?\s*(?:d[''`]?apprentissage[s]?)?\s*[:\-–—]?\s*(.*)",
    re.I,
)
_DUREE_RE = re.compile(r"^dur[eé]e\s*(?:\([Hh]\))?\s*[:\-–—]?\s*(.*)", re.I)
_RENDU_RE = re.compile(r"^rendus?\s*(?:\(s\))?\s*[:\-–—]?\s*(.*)", re.I)
_BULLET_RE = re.compile(r"^[-•●▪◦*➤➢→▶⇒]\s+(.+)")
_NEXT_SECTION_AFTER_CONTENT = [
    r"^[eé]valuation",
    r"^assessment\b",
    r"^r[eé]f[eé]rence",
]


def _extract_chapters(lines: List[str]) -> List[Dict[str, Any]]:
    idx = _find_section(lines, _CONTENT_SECTION_STARTS)
    if idx < 0:
        return []

    end = _find_section(lines[idx + 1 :], _NEXT_SECTION_AFTER_CONTENT)
    if end >= 0:
        end = idx + 1 + end
    else:
        end = len(lines)

    sub = lines[idx + 1 : end]
    chapters: List[Dict[str, Any]] = []
    current: Optional[Dict] = None

    for ln in sub:
        # Nouveau bloc séance
        m = _SEANCE_RE.match(ln)
        if m:
            if current:
                chapters.append(current)
            current = {
                "session": m.group(1),
                "title": _clean(m.group(2)),
                "objectives": [],
                "situation": "",
                "duration": "",
                "output": "",
            }
            continue

        if current is None:
            continue

        # Situation d'apprentissage
        ms = _SITUATION_RE.match(ln)
        if ms:
            current["situation"] = _clean(ms.group(1))
            continue

        # Durée
        md = _DUREE_RE.match(ln)
        if md:
            current["duration"] = _clean(md.group(1))
            continue

        # Rendu
        mr = _RENDU_RE.match(ln)
        if mr:
            current["output"] = _clean(mr.group(1))
            continue

        # Objectif / puce
        mb = _BULLET_RE.match(ln)
        if mb:
            current["objectives"].append(_clean(mb.group(1)))
            continue

        # Ligne avec "(Bloom" → objectif
        if re.search(r"\(?bloom\s*[:\-]", ln, re.I):
            current["objectives"].append(_clean(ln))

    if current:
        chapters.append(current)

    return chapters


# ═══════════════════════════════════════════════════════════════════════════════
# EXTRACTION DU TABLEAU D'ÉVALUATION
# ═══════════════════════════════════════════════════════════════════════════════

_EVAL_SECTION_STARTS = [
    r"^[eé]valuation\b",
    r"^assessment\b",
]
_NEXT_SECTION_AFTER_EVAL = [
    r"r[eé]f[eé]rence",
    r"bibliograph",
]

# Correspondances colonnes
_EVAL_COL_KEYS = {
    "oral": ["oral"],
    "written": ["written", "exam", "mcq", "qcm", "écrit", "ecrit"],
    "homework": ["report", "homework", "devoir", "rapport"],
    "presentation": ["presentation", "présentation"],
    "tp": [r"\btp\b", "lab", "pratique"],
    "project": ["project", "projet"],
}


def _row_matches_col(cell: str, keys: List[str]) -> bool:
    c = cell.lower()
    for k in keys:
        if re.search(k, c, re.I):
            return True
    return False


def _is_marked_cell(value: str) -> bool:
    if not value:
        return False
    text = value.strip()
    if not text:
        return False
    if re.search(r"[✓✔√]", text):
        return True
    if re.search(r"\b[xX]\b", text):
        return True
    return bool(re.match(r"^(?:yes|oui|true|1|ok|v)$", text, re.I))


def _extract_evaluation(lines: List[str], file_path: Optional[str] = None) -> List[Dict[str, Any]]:
    # Attempt coordinate-based PDF extraction first if file_path is a PDF
    if file_path and file_path.lower().endswith(".pdf"):
        try:
            import fitz
            doc = fitz.open(file_path)
            eval_page = None
            # Find the best page containing evaluation grid (evaluation + competency / X marks)
            for page in doc:
                text = page.get_text()
                lower_text = text.lower()
                if any(w in lower_text for w in ['evaluation', 'assessment', 'évaluation']):
                    # Ensure page has isolated X marks or checkbox symbols
                    if re.search(r"\b[xX]\b|[✓✔√]", text):
                        rows = _extract_evaluation_coords(page)
                        if rows:
                            doc.close()
                            return rows
            doc.close()
        except Exception as e:
            print(f"[WARN] Coordinate-based evaluation extraction failed: {e}. Falling back to text-based extraction.")
            print(f"[WARN] Coordinate-based evaluation extraction failed: {e}. Falling back to text-based extraction.")

    idx = _find_section(lines, _EVAL_SECTION_STARTS)
    if idx < 0:
        return []

    end = _find_section(lines[idx + 1 :], _NEXT_SECTION_AFTER_EVAL)
    if end >= 0:
        end = idx + 1 + end
    else:
        end = len(lines)

    sub = lines[idx + 1 : end]
    rows: List[Dict[str, Any]] = []

    def _extract_from_row(cells: List[str], header_cells: List[str]) -> Dict[str, Any]:
        if not cells or len(cells) < 2:
            return {}
        competence = cells[0].strip()
        if not competence or re.match(r"^[\-:]+$", competence):
            return {}

        row: Dict[str, Any] = {"competence": competence}
        for col_key, col_patterns in _EVAL_COL_KEYS.items():
            row[col_key] = False
            for ci, hdr in enumerate(header_cells[1:], 1):
                if _row_matches_col(hdr, col_patterns):
                    val = cells[ci] if ci < len(cells) else ""
                    row[col_key] = _is_marked_cell(val)
                    break
        return row

    # Two strategies:
    # 1. Markdown/pipe table  →  | Compétence | X | | X | ...
    # 2. Flat text blocks: "Compétence\nX\nX\n..."

    # ── Strategy 1: pipe table ───────────────────────────────────────────────
    pipe_rows = [ln for ln in sub if ln.strip().startswith("|") and "|" in ln[1:]]
    if pipe_rows:
        # First pipe row = headers
        header_cells = [c.strip() for c in pipe_rows[0].strip("|").split("|")]
        for pr in pipe_rows[1:]:
            if re.match(r"^\|[\s:\-|]+\|?$", pr):
                continue  # separator
            cells = [c.strip() for c in pr.strip("|").split("|")]
            row = _extract_from_row(cells, header_cells)
            if row:
                rows.append(row)
        if rows:
            return rows

    # ── Strategy 2: flat text ─────────────────────────────────────────────────
    _X_RE    = re.compile(r"^\s*(?:[xX]|[✓✔√])\s*$")
    # OCR noise lines to skip entirely (not column keywords, not competence text)
    _OCR_NOISE = re.compile(
        r"^(>|<|se\s+former\s+autrement|honoris.*universities?|\[.*\]|[|\\/<>]+)$",
        re.I,
    )
    _HDR_KW  = re.compile(
        r"^(oral|assessment|written|exam/?|mcq|qcm|writte|writt|n|report/?|homework|homew|ork|devoir|rapport|"
        r"pr[eé]sentation|presentation|presenta|tion|tp|lab|project|projet|"
        r"compétence|competenc[ey]|[eé]valuation|competency)$",
        re.I,
    )

    # ── Phase A: split into "header zone" + "data zone" ──────────────────────
    first_x = None
    for j, ln in enumerate(sub):
        if _X_RE.match(ln.strip()):
            first_x = j
            break

    if first_x is None:
        return rows

    header_zone = sub[:first_x]
    data_start  = first_x

    # ── Phase B: detect col_order from header_zone ───────────────────────────
    col_order = ["oral", "written", "homework", "presentation", "tp", "project"]
    detected: List[str] = []
    for ln in header_zone:
        s = ln.strip().lower()
        for col_key, col_patterns in _EVAL_COL_KEYS.items():
            if col_key not in detected and _row_matches_col(s, col_patterns):
                detected.append(col_key)
    if len(detected) >= 4:
        col_order = detected
    n_cols = len(col_order)

    # ── Phase C: find where competence text starts in header_zone ────────────
    comp_start_in_header = first_x
    for j in range(first_x - 1, -1, -1):
        ln = sub[j].strip()
        if _HDR_KW.match(ln) or _OCR_NOISE.match(ln):
            comp_start_in_header = j + 1
            break
        if j == 0:
            comp_start_in_header = 0

    first_comp_parts = [sub[j].strip() for j in range(comp_start_in_header, first_x)
                        if sub[j].strip() and not _OCR_NOISE.match(sub[j].strip())]

    # ── Phase D: walk data zone ───────────────────────────────────────────────
    pending_comp: List[str] = first_comp_parts

    i = data_start
    while i < len(sub):
        ln = sub[i].strip()

        if not ln:
            i += 1
            continue

        # Skip residual header keywords and OCR noise lines
        if _HDR_KW.match(ln) or _OCR_NOISE.match(ln):
            i += 1
            continue

        if _X_RE.match(ln) and pending_comp:
            x_positions: List[int] = []
            col_slot = 0
            k = i
            while k < len(sub) and col_slot < n_cols:
                nxt = sub[k].strip()
                if not nxt:
                    k += 1
                    continue
                if _X_RE.match(nxt):
                    x_positions.append(col_slot)
                    col_slot += 1
                    k += 1
                elif _HDR_KW.match(nxt):
                    col_slot += 1
                    k += 1
                else:
                    break

            competence = " ".join(pending_comp).strip()
            if len(competence) >= 3 and _is_valid_competence_text(competence):
                row: Dict[str, Any] = {"competence": competence}
                for ci, col_key in enumerate(col_order):
                    row[col_key] = (ci in x_positions)
                for col_key in _EVAL_COL_KEYS:
                    if col_key not in row:
                        row[col_key] = False
                rows.append(row)

            pending_comp = []
            i = k
            continue

        pending_comp.append(ln)
        i += 1

    return rows


def _is_valid_competence_text(text: str) -> bool:
    """True if text is a genuine competency statement, False if it is a reference/noise."""
    if not text or len(text) < 5:
        return False
    lower = text.lower()
    
    # Comprehensive list to reject:
    # - Section headers (Références, References, Bibliographic, etc.)
    # - Publisher/edition indicators (ISBN, Éditions, Edition, etc.)
    # - Known publishers and organizations
    # - Technical reference codes and metadata
    # - "Support de certification" and similar official documents
    invalid_keywords = [
        # Section headers and reference indicators
        "matrice de compétences", "matrice de competence", "références", "references",
        "bibliograph", "webographie", "sitograph", "ouvrage", "édition", "edition",
        "supports de certific", "support certif",
        
        # Publishers and printed book indicators
        "isbn", "issn", "d.o.i", "doi:", "p.", "pp.", "pages", "pages -",
        "gualino", "ellipses", "litec", "puf", "economica", "cedidac",
        "springer", "pearson", "dunod", "masson", "nathan", "armand colin",
        "penguin", "oxford", "cambridge", "wiley", "routledge", "sage",
        
        # Organizations, events, official docs
        "se former autrement", "honoris united", "objectif(s) touché(s)", "sdg",
        "sustainable development goal", "un goal", "organisation", "organization",
        "united nations", "nations unies", "unesco", "oecd", "ocde",
        
        # Technical reference metadata patterns
        "d50", "ref:", "ref-", "code:", "code -", "training", "course code",
        "release", "version", "v.", "v.0", "v.1", "v.2", "v.3",
        
        # Documentation and material types  
        "white paper", "datasheet", "technical report", "research paper",
        "conference paper", "journal article", "thesis", "dissertation"
    ]
    
    if any(k in lower for k in invalid_keywords):
        return False
    
    # Reject if it looks like a publication line with year or edition
    # e.g., ", 2007 :", "4ème éd.", "2nd edition"
    if re.search(r"\b(19\d\d|20\d\d)\b.*:", lower):
        return False
    if re.search(r"\b\d+(?:st|nd|rd|th|è?me)?\s+(?:éd|edition|ed\.?|release)\b", lower):
        return False
    
    # Reject if it's mostly just a reference code or identifier
    # e.g., "D50079FR20" or contains too many uppercase/codes
    if re.match(r"^[A-Z0-9\-_]{6,}$", text.strip()):
        return False
    
    # Reject if line starts with known reference patterns
    if re.match(r"^[A-Z]\d{2,}[A-Z]+\d+|^[Rr]ef[A-Z]?\d+", text.strip()):
        return False
    
    return True


def _extract_evaluation_coords(page) -> List[Dict[str, Any]]:
    words = page.get_text("words")
    if not words:
        return []

    # 1. Locate Evaluation section header Y position on page
    y_eval_section = 0.0
    for w in words:
        cleaned = w[4].strip(".,:/|-()[]").lower()
        if cleaned in ["évaluation", "evaluation", "assessment"]:
            y_eval_section = w[1]
            break

    # Extended column patterns supporting French & English header variations
    col_patterns = {
        0: re.compile(r"^(oral|assessment|oral/|\(?oral\)?)$", re.I),
        1: re.compile(r"^(written|exam/?|mcq|qcm|writte|writt|[eé]crit|examen|ecrit)$", re.I),
        2: re.compile(r"^(report/?|homework|homew|devoir|rapport|rendu|homework/)$", re.I),
        3: re.compile(r"^(presentation|presenta|pr[eé]sentation|presentati|soutenance)$", re.I),
        4: re.compile(r"^(tp|lab|pratique|travaux)$", re.I),
        5: re.compile(r"^(project|projet)$", re.I)
    }

    header_words = []
    for w in words:
        x0, y0, x1, y1, text = w[0], w[1], w[2], w[3], w[4]
        # Must be at or below evaluation section header if found
        if y_eval_section > 0 and y0 < (y_eval_section - 10):
            continue
        cleaned = text.strip(".,:/|-()[]").lower()
        for col_idx, pat in col_patterns.items():
            if pat.match(cleaned):
                header_words.append((col_idx, x0, y0, x1, y1, text))
                break

    col_centers = {}
    if header_words:
        # Group header words by col_idx and compute average X center
        for col_idx in range(6):
            matches = [(w[1] + w[3]) / 2 for w in header_words if w[0] == col_idx]
            if matches:
                col_centers[col_idx] = sum(matches) / len(matches)

    # Standard grid positions relative to page width (typically ~595pt width)
    default_centers = {0: 310.0, 1: 360.0, 2: 410.0, 3: 460.0, 4: 510.0, 5: 550.0}
    for col_idx in range(6):
        if col_idx not in col_centers:
            col_centers[col_idx] = default_centers[col_idx]

    # Compute y_header_max (bottom Y coordinate of table header row)
    if header_words:
        header_y1_list = [w[4] for w in header_words]
        y_header_max = max(header_y1_list) + 3.0
    elif y_eval_section > 0:
        y_header_max = y_eval_section + 25.0
    else:
        y_header_max = 0.0

    stop_words_pat = re.compile(
        r"(r[eé]f[eé]rences?|references?|bibliograph|matrice|comp[eé]tence\s*n[°o]?|objectif\(s\)|touch[eé]\(s\)|sdg)",
        re.I
    )
    y_stop = page.rect.height
    for w in words:
        x0, y0, x1, y1, text = w[0], w[1], w[2], w[3], w[4]
        if y0 > y_header_max:
            cleaned_word = text.strip(".,:/|-()[]").lower()
            if stop_words_pat.search(cleaned_word):
                y_stop = min(y_stop, y0)

    eval_words = []
    for w in words:
        x0, y0, x1, y1, text = w[0], w[1], w[2], w[3], w[4]
        if y_header_max <= y0 < y_stop:
            eval_words.append(w)

    if not eval_words:
        return []

    lines_dict = {}
    for w in eval_words:
        y0 = w[1]
        found_line = False
        for ly in lines_dict:
            if abs(y0 - ly) < 5:
                lines_dict[ly].append(w)
                found_line = True
                break
        if not found_line:
            lines_dict[y0] = [w]

    sorted_y = sorted(lines_dict.keys())
    rows = []
    current_competence_words = []
    current_x_marks = []

    X_patterns = [r"^[xX]$", r"^[✓✔√]$"]

    for ly in sorted_y:
        line_words = lines_dict[ly]
        line_words.sort(key=lambda w: w[0])
        left_words = []
        right_x_centers = []

        for w in line_words:
            x0, y0, x1, y1, text = w[0], w[1], w[2], w[3], w[4]
            cx = (x0 + x1) / 2
            is_x = any(re.match(pat, text.strip()) for pat in X_patterns)
            if cx >= 290:
                if is_x:
                    right_x_centers.append(cx)
            else:
                left_words.append(w)

        if right_x_centers:
            if current_competence_words:
                comp_text = " ".join(w[4] for w in current_competence_words).strip()
                comp_text = re.sub(r"^[\|\s\-\:]+", "", comp_text)
                comp_text = re.sub(r"[\|\s\-\:]+$", "", comp_text).strip()
                if len(comp_text) >= 5 and _is_valid_competence_text(comp_text):
                    row = {"competence": comp_text}
                    col_keys = ["oral", "written", "homework", "presentation", "tp", "project"]
                    for k in col_keys:
                        row[k] = False
                    for cx in current_x_marks:
                        closest_col_idx = min(col_centers.keys(), key=lambda idx: abs(col_centers[idx] - cx))
                        if 0 <= closest_col_idx < len(col_keys):
                            row[col_keys[closest_col_idx]] = True
                    rows.append(row)

            current_competence_words = left_words
            current_x_marks = right_x_centers
        else:
            # Check if left_words starts a new competence sentence (e.g. Action verb or uppercase bullet)
            left_str = " ".join(w[4] for w in left_words).strip()
            starts_new_competence = bool(re.match(
                r"^(?:d[eé]finir|expliquer|analyser|concevoir|d[eé]velopper|appliquer|identifier|d[eé]crire|evaluer|[eé]valuer|cr[eé]er|utiliser|manipuler|citer|nommer|distinguer|comparer|illustrer|d[eé]duire)\b",
                left_str, re.I
            ))
            if starts_new_competence and current_competence_words:
                # Flush existing accumulated competence before starting new one
                comp_text = " ".join(w[4] for w in current_competence_words).strip()
                comp_text = re.sub(r"^[\|\s\-\:]+", "", comp_text)
                comp_text = re.sub(r"[\|\s\-\:]+$", "", comp_text).strip()
                if len(comp_text) >= 5 and _is_valid_competence_text(comp_text):
                    row = {"competence": comp_text}
                    col_keys = ["oral", "written", "homework", "presentation", "tp", "project"]
                    for k in col_keys:
                        row[k] = False
                    for cx in current_x_marks:
                        closest_col_idx = min(col_centers.keys(), key=lambda idx: abs(col_centers[idx] - cx))
                        if 0 <= closest_col_idx < len(col_keys):
                            row[col_keys[closest_col_idx]] = True
                    rows.append(row)
                current_competence_words = left_words
                current_x_marks = []
            else:
                current_competence_words.extend(left_words)

    if current_competence_words:
        comp_text = " ".join(w[4] for w in current_competence_words).strip()
        comp_text = re.sub(r"^[\|\s\-\:]+", "", comp_text)
        comp_text = re.sub(r"[\|\s\-\:]+$", "", comp_text).strip()
        if len(comp_text) >= 5 and _is_valid_competence_text(comp_text):
            row = {"competence": comp_text}
            col_keys = ["oral", "written", "homework", "presentation", "tp", "project"]
            for k in col_keys:
                row[k] = False
            for cx in current_x_marks:
                closest_col_idx = min(col_centers.keys(), key=lambda idx: abs(col_centers[idx] - cx))
                if 0 <= closest_col_idx < len(col_keys):
                    row[col_keys[closest_col_idx]] = True
            rows.append(row)

    return rows


# ═══════════════════════════════════════════════════════════════════════════════
# EXTRACTION DES RÉFÉRENCES
# ═══════════════════════════════════════════════════════════════════════════════

_REF_SECTION_STARTS = [
    r"r[eé]f[eé]rences?\s+bibliograph",
    r"bibliograph",
    r"^r[eé]f[eé]rences?\s*[:\-–—]?\s*$",
    r"^r[eé]f[eé]rences?\s*[:\-–—]",
    r"^references?\s*[:\-–—]?\s*$",
    r"^references?\s*[:\-–—]",
    r"^bibliographic\s+references?\s*[:\-–—]?\s*$",
    r"^bibliographic\s+references?\s*[:\-–—]",
    r"^bibliography\s*[:\-–—]?\s*$",
    r"^bibliography\s*[:\-–—]",
]


def _extract_references(lines: List[str], file_path: Optional[str] = None) -> List[str]:
    idx = _find_section(lines, _REF_SECTION_STARTS)
    if idx < 0:
        return []

    sub = lines[idx + 1:]
    refs: List[str] = []

    # Hard stop at section keywords and noise patterns
    _STOP = re.compile(
        r"bonne sant|eau propre|objectif.*d[eé]vel|developpement durable|"
        r"objectif.*touch|objectif\(s\)|bonne sante|assainissement|energie propre|"
        r"^objectif|^objectives|^évaluation|^evaluation",
        re.I,
    )
    
    _SKIP_LINE = re.compile(
        r"^(code|description|titre|auteur|ann[eé]e|\d{1,2}(\s+\d{1,2})*|r[eé]f[eé]rences?|bibliograph.*)$",
        re.I,
    )

    # Bullet detection: either "• text…" on same line OR lone "•" followed by content on next line
    # Match a bullet character optionally followed by content
    lone_bullet_pat = r"^(?:[-•*●▪])\s*$"      # just the symbol
    bullet_with_text_pat = r"^(?:[-•*●▪]|\[?\d+\]?\s*|\d+\.\s*)\w"  # bullet + word

    # Detect if this references block uses bullets/numbers
    has_bullets = False
    for ln in sub:
        ln_strip = ln.strip()
        if _STOP.search(ln_strip):
            break
        if re.match(bullet_with_text_pat, ln_strip) or re.match(lone_bullet_pat, ln_strip):
            has_bullets = True
            break

    if has_bullets:
        current_ref = []
        expect_content_after_lone_bullet = False
        for ln in sub:
            ln_strip = ln.strip()
            if not ln_strip:
                continue
            if _STOP.search(ln_strip):
                break
            if _SKIP_LINE.match(ln_strip):
                continue

            is_lone_bullet = bool(re.match(lone_bullet_pat, ln_strip))
            is_bullet_with_text = bool(re.match(bullet_with_text_pat, ln_strip))
            is_bullet = is_lone_bullet or is_bullet_with_text

            if is_bullet:
                if current_ref and not expect_content_after_lone_bullet:
                    ref_str = " ".join(current_ref).strip()
                    if len(ref_str) > 10:
                        refs.append(ref_str)
                    current_ref = []

                if is_lone_bullet:
                    # Content will come on the next line(s)
                    expect_content_after_lone_bullet = True
                else:
                    expect_content_after_lone_bullet = False
                    m = re.match(r"^(?:[-•*●▪]|\[?\d+\]?\s*|\d+\.\s*)\s*(.*)", ln_strip)
                    content = m.group(1).strip()
                    if content:
                        current_ref.append(content)
            else:
                if expect_content_after_lone_bullet:
                    # This line is the content of a lone-bullet reference
                    if current_ref:
                        ref_str = " ".join(current_ref).strip()
                        if len(ref_str) > 10:
                            refs.append(ref_str)
                        current_ref = []
                    current_ref.append(ln_strip)
                    expect_content_after_lone_bullet = False
                else:
                    if not current_ref:
                        current_ref.append(ln_strip)
                    else:
                        if not any(w in ln_strip.lower() for w in ["objectif", "touché"]):
                            current_ref.append(ln_strip)
        if current_ref:
            ref_str = " ".join(current_ref).strip()
            if len(ref_str) > 10:
                refs.append(ref_str)
    else:
        # No bullets — treat each meaningful line as its own reference.
        # A ref-code (e.g. D50079FR20) is followed by one or more description lines.
        i = 0
        while i < len(sub):
            ln = sub[i].strip()
            if not ln:
                i += 1
                continue
            if _STOP.search(ln):
                break
            if _SKIP_LINE.match(ln):
                i += 1
                continue

            is_ref_code = bool(re.match(r"^[A-Z][A-Z0-9\-]{4,25}$", ln))
            if is_ref_code:
                # Collect description lines that follow, until blank/next ref-code/stop
                desc_parts = []
                k = i + 1
                while k < len(sub):
                    nxt = sub[k].strip()
                    if not nxt:
                        k += 1
                        continue
                    if (_STOP.search(nxt)
                            or _SKIP_LINE.match(nxt)
                            or re.match(r"^[A-Z][A-Z0-9\-]{4,25}$", nxt)):
                        break
                    desc_parts.append(nxt)
                    k += 1
                i = k
                if desc_parts:
                    refs.append(f"{ln} — {' '.join(desc_parts)}")
                else:
                    refs.append(ln)
            else:
                if len(ln) > 10 and not any(w in ln.lower() for w in ["objectif", "touché"]):
                    refs.append(ln)
                i += 1

    # Clean up and deduplicate
    clean_refs = []
    seen = set()
    for r in refs:
        r_clean = re.sub(r"\s+", " ", r).strip()
        # Remove leading bullet/pipe artefacts
        r_clean = re.sub(r"^[•\-\*\|\s]+", "", r_clean).strip()
        # Skip entries that are only punctuation at end (truncated) - keep if has real content
        if (r_clean and len(r_clean) > 10
                and r_clean.lower() not in seen
                and not any(w in r_clean.lower() for w in [
                    "objectif", "touché", "se former autrement", "bibliograph"
                ])):
            clean_refs.append(r_clean)
            seen.add(r_clean.lower())

    return clean_refs[:8]


# ═══════════════════════════════════════════════════════════════════════════════
# POINT D'ENTRÉE PUBLIC
# ═══════════════════════════════════════════════════════════════════════════════

def extract_fiche_data(raw_text: str, file_path: Optional[str] = None) -> Dict[str, Any]:
    cleaned = _clean(raw_text)
    lines = _strip_lines(cleaned)

    meta = _extract_metadata(lines)
    objective = _extract_objective(lines)
    learning_outcomes = _extract_learning_outcomes(lines)
    chapters = _extract_chapters(lines)
    evaluation = _extract_evaluation(lines, file_path)
    references = _extract_references(lines, file_path)

    return {
        **meta,
        "objective": objective,
        "learning_outcomes": learning_outcomes,
        "chapters": chapters,
        "evaluation": evaluation,
        "references": references,
    }
