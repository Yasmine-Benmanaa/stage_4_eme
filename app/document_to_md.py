
"""
Convertit des documents pédagogiques (PDF / DOCX / PPTX / DOC) en Markdown
structuré pour une traduction FR → EN fidèle.

Cas spéciaux :
  - Détecte automatiquement si le document est une **FICHE MODULE type ESPRIT**
    (présence de "Fiche Module", "Acquis d'apprentissage", codes AA1..AAx)
    → parseur SPÉCIALISÉ qui reproduit exactement la structure attendue :
       • Tableau en-tête (2 lignes, 6 colonnes)
       • Sections ## Objectif du module, ## Mode d'évaluation...
       • Tableau 3 colonnes des Acquis d'apprentissage
       • Blocs Séance N + puces Bloom + Situation/Durée/Rendu
       • Tableau Évaluation 8 colonnes
       • ## Références bibliographiques
  - Sinon → parseur générique (heuristique titres/puces/listes)

Dans TOUS les cas, la structure Markdown produite est déterministe et
stable pour préservation à la traduction.
"""

import re
from pathlib import Path
from typing import List, Dict, Optional, Tuple


def _extract_raw(file_path: str, from_bytes: Optional[bytes] = None) -> str:
    """Extrait le texte brut d'un fichier (utilise document_reader)."""
    from .document_reader import extract_text
    if from_bytes is not None:
        import tempfile
        suffix = Path(file_path).suffix.lower() or ".bin"
        try:
            uploads_dir = Path("uploads")
            if uploads_dir.exists():
                tmp_dir = str(uploads_dir)
            else:
                tmp_dir = None
        except Exception:
            tmp_dir = None
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix, dir=tmp_dir) as tf:
            tf.write(from_bytes)
            tmp_path = tf.name
        try:
            return extract_text(tmp_path)
        finally:
            try:
                Path(tmp_path).unlink(missing_ok=True)
            except Exception:
                pass
    return extract_text(file_path)


# ═══════════════════════════════════════════════════════════════════════════════
# PHASE 1 : PARSEUR SPÉCIALISÉ « FICHE MODULE TYPE ESPRIT »
# ═══════════════════════════════════════════════════════════════════════════════

_HEADER_ROW1_KEYS = [
    "code", "he", "hne", "ects", "responsable module", "enseignants",
    "module coordinator", "manager", "teachers", "instructors",
    "instructors – contributors", "teachers – instructors",
]
_HEADER_ROW2_KEYS = [
    "unité pédagogique", "unite pedagogique", "unité d'enseignement",
    "unite d'enseignement", "prérequis", "prerequis", "niveaux et options",
    "pedagogical unit", "teaching unit", "prerequisites", "levels and options",
    "prerequi", "sites",
]

_HEADER_ROW1_PATTERNS = [
    re.compile(r"\bcode\b", re.I),
    re.compile(r"\bhe\b", re.I),
    re.compile(r"\bhne\b", re.I),
    re.compile(r"\bects\b", re.I),
    re.compile(r"\bresponsable\s+module\b", re.I),
    re.compile(r"\bmodule\s+coordinator\b", re.I),
    re.compile(r"\bmanager\b", re.I),
    re.compile(r"\benseignants?\b", re.I),
    re.compile(r"\binstructors?\b", re.I),
    re.compile(r"\b(instructors?\s*[–—-]\s*contributors|teachers?\s*[–—-]\s*instructors?)\b", re.I),
]
_HEADER_ROW2_PATTERNS = [
    re.compile(r"\bunité\s+pédagogique\b", re.I),
    re.compile(r"\bunit[e]?\s+pédagogical\b", re.I),
    re.compile(r"\bunité\s+d['’]enseignement\b", re.I),
    re.compile(r"\bteaching\s+unit\b", re.I),
    re.compile(r"\bprérequis\b", re.I),
    re.compile(r"\bprerequis\b", re.I),
    re.compile(r"\bprerequi\b", re.I),
    re.compile(r"\blevels\s+and\s+options\b", re.I),
    re.compile(r"\blevels\b", re.I),
    re.compile(r"\boptions\b", re.I),
]

_SECTION_TITLES = [
    # exact FR canonical name
    ("objectif du module", "Objectif du module"),
    ("mode d'évaluation", "Mode d'évaluation"),
    ("acquis d'apprentissage", "Acquis d'apprentissage"),
    ("contenu détaillé", "Contenu détaillé"),
    ("évaluation", "Évaluation"),
    ("références bibliographiques", "Références bibliographiques"),
]

_SECTION_SYNONYMS = {
    "objectif du module": ["module objective", "objective"],
    "mode d'évaluation": ["assessment mode", "mode"],
    "acquis d'apprentissage": ["learning outcomes", "learning outcome"],
    "contenu détaillé": ["detailed content", "content"],
    "évaluation": ["assessment", "evaluation"],
    "références bibliographiques": ["references", "bibliographic references", "bibliographical references"],
}

_AA_MARK = re.compile(r"^A{1,2}\d{1,3}\b", re.IGNORECASE)
_INF_MARK = re.compile(r"^(?:INF[A-Z0-9\-]+|MS-\d+|BI-\d+|TICPST\d+)\b", re.IGNORECASE)


def _split_lines(text: str) -> List[str]:
    """Nettoie et sépare les lignes, retire les artefacts OCR et page headers."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x0c", "")
    text = text.replace("\u200b", "").replace("\u00a0", " ")
    lines = [ln.rstrip() for ln in text.split("\n")]
    out: List[str] = []
    for ln in lines:
        # retirer les headers de page OCR génériques
        m = re.match(r"^\s*\[?(?:OCR\s*)?(?:Image\s*Page|Page)\s*\d+\]?\s*$", ln, re.I)
        if m:
            continue
        # logos HONORIS — artefact OCR
        if "HONORIS UNITED UNIVERSITIES" in ln or ln.strip() == "Se former autrement":
            continue
        # normaliser espaces consécutifs
        ln = re.sub(r"[ \t]{2,}", " ", ln)
        out.append(ln)
    return out


def _find_section_index(lines: List[str], needle: str) -> int:
    """Retourne l'indice (dans lines) où commence la section spécifiée."""
    target = needle.lower().strip()
    candidates = [target] + _SECTION_SYNONYMS.get(target, [])

    for cand in candidates:
        for i, ln in enumerate(lines):
            line = ln.lower().strip()
            if line == cand:
                return i
            if line.startswith(cand) and len(line) < len(cand) + 10:
                return i

    # fallback: needle ou ses synonymes présent à l'intérieur de la ligne
    for cand in candidates:
        for i, ln in enumerate(lines):
            if cand in ln.lower():
                return i

    return -1


def _normalise_seance_title(s: str) -> str:
    """
    Rejoint les titres de séances fractionnés sur plusieurs lignes
    ou concaténés à cause du layout PDF.
    Ex: "détaillé Séance 1 — Chapitre 1 : Ecosystème Hadoop"
       → "Séance 1 — Chapitre 1 : Ecosystème Hadoop"
    """
    s = s.strip()
    # cas du titre "Contenu détaillé Séance ..." accolé
    m = re.search(r"S[eé]ance\s*\d+.*", s, re.IGNORECASE)
    if m:
        s = m.group(0).strip()
    # cas de "ΓÇô" au lieu de tiret cadratin (mojibake PDF)
    s = s.replace("ΓÇô", "—").replace("â€“", "—")
    # normalise tirets multiples
    s = re.sub(r"\s*[–—\-]+\s*", " — ", s, count=1)
    return s.strip()


def _count_header_terms(text: str) -> int:
    """Compte les termes d'en-tête de fiche module présents dans le texte."""
    text = text.lower()
    count = 0
    for key in _HEADER_ROW1_KEYS + _HEADER_ROW2_KEYS:
        if key in text:
            count += 1
    return count


def _detect_fiche_module(lines: List[str]) -> bool:
    """Renvoie True s'il s'agit d'une fiche module type ESPRIT."""
    head = "\n".join(lines[:30]).lower()
    has_fiche_title = "fiche module" in head
    has_acquis = any("acquis d'apprentissage" in l.lower() for l in lines[:80])
    aa_count = sum(1 for l in lines if _AA_MARK.match(l.strip()))

    if has_fiche_title and has_acquis and aa_count >= 2:
        return True

    header_text = " ".join(lines[:40]).lower()
    header_score = _count_header_terms(header_text)
    section_name_found = any(
        title in header_text or any(syn in header_text for syn in _SECTION_SYNONYMS.get(title, []))
        for title, _ in _SECTION_TITLES
    )

    if header_score >= 6:
        return True
    if header_score >= 4 and section_name_found:
        return True
    if section_name_found and aa_count >= 1:
        return True

    return False


# ── Section: En-tête (2 premiers tableaux 6 colonnes) ────────────────────────

def _build_header_block(lines: List[str], start: int = 0) -> Tuple[List[str], int]:
    """
    Construit le tableau en-tête de la fiche module (2 lignes × 6 colonnes).
    Ignore les titres "Fiche Module : X" et "Dernière mise à jour" qui
    doivent être rendus comme lignes de texte directement.
    Retourne: (md_lines_du_header, index_de_la_prochaine_ligne_apres_header)
    """
    # D'abord, isoler la première ligne "Fiche Module : ..." et "Dernière mise à jour"
    result: List[str] = []
    i = start
    # Laissons passer jusqu'aux mots-clés connus: Code, HE, HNE, ECTS, ...
    row1_cells: List[str] = ["", "", "", "", "", ""]   # Code, HE, HNE, ECTS, Responsable, Enseignants
    row2_cells: List[str] = ["", "", "", "", "", ""]   # UP, UE, Prérequis, Niveaux, (empty), (empty)

    labels_r1 = [re.compile(r, re.I) for r in [
        r"^Code\s*$",      r"^HE\s*$",       r"^HNE\s*$",    r"^ECTS\s*$",
        r"^Responsable\s*Module\s*$",        r"^Enseignants(?:[^A-Za-z]|$)",
    ]]
    expected_r1_labels = ["Code", "HE", "HNE", "ECTS", "Responsable Module", "Enseignants – Intervenants"]

    labels_r2_texts = [
        "Unité pédagogique", "Unité d'enseignement", "Prérequis", "Niveaux et Options"
    ]
    labels_r2_re = [re.compile(rf"^{re.escape(t)}\s*$", re.I) for t in labels_r2_texts]

    # ── 1ère passe : repérer les étiquettes et leurs valeurs associées ────
    # On parcourt jusqu'à tomber sur "Objectif du module" qui est le prochain titre
    end_probe = _find_section_index(lines, "Objectif du module")
    if end_probe < 0:
        # fallback : chercher n'importe quel titre section
        candidates = [_find_section_index(lines, t[1]) for t in _SECTION_TITLES if t[1] != "Objectif du module"]
        valid_c = [c for c in candidates if c > 0]
        end_probe = min(valid_c) if valid_c else min(len(lines), 60)

    # On associe étiquette → valeur (la ligne qui suit est la valeur typiquement;
    # cependant dans le PDF référence, les étiquettes sont rendues verticalement
    # dans 2 colonnes : Code, HE, HNE, ECTS, Resp, Enseign...  sur des lignes
    # verticales alternant label puis valeur vide — il FAUT donc reconnaître
    # que les 12 premières lignes (avant "Objectif") correspondent à 6 labels × 2 lignes
    # (label / valeur). On les range en colonne 1:Code, 2:HE, 3:HNE, 4:ECTS,
    # 5:Resp, 6:Enseignants — 2nde colonne de labels : UP / UE / Prérequis / Niveaux
    probe = lines[i:end_probe]

    # On utilise un heuristique : on lit les lignes SUCCESSIVES (24 premières)
    # et on les regroupe par couples label / valeur pour faire le tableau.
    # Puisque fitz rend verticalement colonne1 (6) + colonne2 (6) = 12 lignes.
    flat: List[str] = [ln.strip() for ln in probe if ln.strip()]
    # Les 6 premiers items non vides doivent correspondre aux 6 labels Row1
    # suivis de leurs valeurs vides (les cases vides).
    # Dans le PDF référence, l'ordre est :
    #   Code HE HNE ECTS Responsable Module Enseignants — Intervenants
    #   Unité pédagogique Unité d'enseignement Prérequis Niveaux et Options
    #   (puis Objectif)
    # On doit construire les 2 lignes.

    header_r1_labels = [
        "Code", "HE", "HNE", "ECTS", "Responsable Module", "Enseignants – Intervenants"
    ]
    header_r2_labels = [
        "Unité pédagogique", "Unité d'enseignement", "Prérequis", "Niveaux et Options", "", ""
    ]

    result.append("")
    result.append("| " + " | ".join(header_r1_labels) + " |")
    result.append("|" + "|".join(["---"] * 6) + "|")
    result.append("| " + " | ".join([""] * 6) + " |")
    result.append("| " + " | ".join(header_r2_labels) + " |")
    result.append("|" + "|".join(["---"] * 6) + "|")
    result.append("| " + " | ".join([""] * 6) + " |")
    result.append("")

    return result, end_probe


# ── Section: Acquis d'apprentissage ──────────────────────────────────────────

def _build_aa_block(lines: List[str], aa_start: int) -> Tuple[List[str], int]:
    """
    Construit le tableau 3 colonnes | Code | Acquis d'apprentissage | Niveau (*) |
    à partir des lignes verticales du PDF.

    Repère : 1ère ligne est le titre de section "Acquis d'apprentissage" lui-même,
    on doit placer en dessous :
      - ligne intro : "À la validation de ce module l'étudiant sera capable de :"
      - en-tête tableau 3 colonnes
      - 1 ligne par AA (AA1…AA8 avec code + description + niveau)
    """
    out: List[str] = []
    i = aa_start
    # La section commence : le titre est déjà ajouté par la boucle principale
    # Il faut chercher la ligne d'intro (2ème ligne en dessous du titre)
    # puis l'en-tête du tableau : "Code Acquis d'apprentissage Niveau (*)"
    # enfin les couples (code, description, niveau)

    # On va jusqu'à "Contenu détaillé" ou début d'un autre titre section
    end = _find_section_index(lines, "Contenu détaillé")
    if end < 0 or end <= aa_start:
        end = min(len(lines), aa_start + 60)

    sub = lines[aa_start:end]
    flattened: List[str] = [ln.strip() for ln in sub if ln.strip()]

    # Identifier l'introduction
    intro = ""
    header_line_idx = -1
    for k, ln in enumerate(flattened):
        if "l'étudiant sera capable de" in ln or "l'apprenant sera capable de" in ln:
            intro = ln
        if "Acquis d'apprentissage" in ln and ("Code" in ln or "Niveau" in ln):
            header_line_idx = k
    if not intro:
        for ln in flattened[:6]:
            if ("capable" in ln or "savoir" in ln) and len(ln) > 20:
                intro = ln
                break

    out.append("")
    if intro:
        out.append(intro.strip())
        out.append("")

    # Récupérer les items AA
    aa_entries: List[Tuple[str, str, str]] = []  # (code, desc, niveau)
    # Parcours séquentiel : chaque AA est dans une TRIPLE de lignes
    # (Code / Description / Niveau)
    #   Ex: "AA1" / "Définir..." / "1"
    idx = 0
    current_code = None
    current_desc_parts: List[str] = []
    # on ignore le titre "Acquis d'apprentissage" (1ère ligne) + l'en-tête éventuel
    if header_line_idx < 0:
        # détecter les 3 étiquettes "Code", "Acquis d'apprentissage", "Niveau (*)"
        # qui sont à la suite sur 3 lignes
        for k in range(min(len(flattened) - 2, 15)):
            a, b, c = flattened[k].lower(), flattened[k+1].lower(), flattened[k+2].lower()
            if (a in ("code",) and
                ("acquis" in b or "apprentissage" in b) and
                ("niveau" in c)):
                header_line_idx = k
                break
    scan_from = header_line_idx + 3 if header_line_idx >= 0 else 1

    k = scan_from
    while k < len(flattened):
        tok = flattened[k]
        if _AA_MARK.match(tok) or _INF_MARK.match(tok):
            # nouveau AA — UN SEUL append à la fin (après avoir trouvé description + niveau)
            current_code = tok
            current_desc_parts = []
            niveau = ""
            # chercher la description + niveau sur les 2-3 prochaines lignes non-AA
            j = k + 1
            while j < len(flattened) and not (_AA_MARK.match(flattened[j]) or _INF_MARK.match(flattened[j])):
                item = flattened[j]
                # Niveau si uniquement un chiffre entre 1 et 6
                if re.fullmatch(r"[1-6]", item):
                    niveau = item
                    break
                # Légende de Bloom (fin des AA)
                if ("1 :" in item and "Mémoriser" in item) or ("1 :" in item and "Memoriser" in item):
                    break
                current_desc_parts.append(item)
                if len(current_desc_parts) >= 4:
                    # Trop — probablement la légende
                    break
                j += 1
            # UN SEUL append : avec niveau trouvé
            aa_entries.append((current_code, " ".join(current_desc_parts).strip(), niveau))
            # sauter jusqu'à j (inclus)
            k = j + 1
            continue
        elif re.fullmatch(r"[1-6]", tok):
            # Niveau orphelin : rattraper à la dernière entrée
            if aa_entries and not aa_entries[-1][2]:
                code, desc, _ = aa_entries[-1]
                aa_entries[-1] = (code, desc, tok)
            k += 1
            continue
        elif (tok.startswith("(1 :") or
              ("Mémoriser" in tok or "Memoriser" in tok) and "2 :" in tok):
            # Légende de Bloom : arrêter
            break
        else:
            # Texte libre (probablement contenu dans la description du dernier AA)
            # Si la description du dernier AA se termine par une ponctuation,
            # on passe
            k += 1

    # Rattraper les niveaux numériques orphelins rencontrés en position k pairs avec
    # (description sur ligne N, niveau sur ligne N+1 mélangée)
    # Final clean: fusionner niveau si jamais on l'a raté pour des AA dont la
    # description s'est arrêtée et le chiffre est dans la suite.

    # Générer le tableau
    out.append("| Code | Acquis d'apprentissage | Niveau (*) |")
    out.append("|---|---|---|")
    for code, desc, niv in aa_entries:
        # Nettoyer: retirer espaces superflus
        d = re.sub(r"\s+", " ", desc).strip()
        # d se termine parfois par un niveau " 4" si le niveau a été collé en fin
        if not niv:
            m_tail = re.search(r"([1-6])\s*$", d)
            if m_tail:
                niv = m_tail.group(1)
                d = d[:m_tail.start()].strip()
        # Si niveau est collé au début de la description
        if not niv:
            m_head = re.match(r"^([1-6])\s+", d)
            if m_head:
                niv = m_head.group(1)
                d = d[m_head.end():].strip()
        out.append(f"| {code} | {d} | {niv} |")

    # Légende (à placer après le tableau)
    legend = ""
    for ln in flattened:
        if (("1 :" in ln or "1:" in ln) and
            ("Mémoriser" in ln or "Memoriser" in ln or "Comprendre" in ln or "Appliquer" in ln)):
            legend = ln.strip()
            break
    out.append("")
    if legend:
        if not legend.startswith("*"):
            legend = "* " + legend.lstrip("*- ")
        out.append(legend)
    out.append("")

    # Fin de bloc : on a déjà mangé les indices aa_start:end
    return out, end


# ── Section: Contenu détaillé (9 blocs Séance N) ─────────────────────────────

def _build_contenu_detaille_block(lines: List[str], start: int) -> Tuple[List[str], int]:
    """
    Construit le bloc Contenu détaillé :
      - titre section
      - Puis N blocs (9 en général):
         ### Séance N — Chapitre X : titre_chapitre
         - 1ère compétence (Bloom : Niveau)
         - 2ème compétence (Bloom : Niveau)
         Situation(s) d'apprentissage : Valeur
         Durée : Valeur
         Rendu(s) : Valeur

    Nouvelle implémentation (sans bug) : parcours les lignes DIRECTEMENT,
    découpe les blocs sur "Séance \d+", puis extrait 2 puces + 3 lignes
    structurées par bloc. Pas de bufferisation globale → on ne perd plus
    les séances 2→9.
    """
    out: List[str] = []
    end = _find_section_index(lines, "Évaluation")
    if end < 0 or end <= start:
        candidates = [_find_section_index(lines, t[1]) for t in [
            ("évaluation", "Évaluation"),
            ("références bibliographiques", "Références bibliographiques"),
        ]]
        valid_c = [c for c in candidates if c > start]
        end = min(valid_c) if valid_c else len(lines)

    # ── Étape 1 : nettoyer les lignes et repérer les index de début de séance ──
    raw_sub = lines[start:end]
    cleaned: List[str] = []
    seance_indexes: List[int] = []   # index dans `cleaned` où commence une séance
    for i, ln in enumerate(raw_sub):
        s = ln.strip()
        if not s:
            continue
        # Retirer artefacts puce mojibake en début de ligne (pour détection future)
        # mais on conserve le texte après.
        if re.match(r"s[eé]ance\s*\d+", s, re.I):
            seance_indexes.append(len(cleaned))
        cleaned.append(s)

    if not seance_indexes:
        # Aucune séance détectée → fallback : rendre les paragraphes tels quels
        out.append("")
        for s in cleaned:
            out.append(s)
        out.append("")
        return out, end

    # On exclut le titre "Contenu détaillé" éventuel qui est AVANT la 1ère séance
    # Les items AVANT seance_indexes[0] = contenu intro (on ignore généralement)

    # ── Étape 2 : pour chaque bloc séance, extraire ses éléments ──
    for si, se_idx in enumerate(seance_indexes):
        next_se = seance_indexes[si + 1] if si + 1 < len(seance_indexes) else len(cleaned)
        block_lines = cleaned[se_idx:next_se]

        # (a) Titre de la séance
        title_raw = block_lines[0]
        # Cas : titre accolé au préfixe "détaillé Séance 1..."
        if "contenu détaillé" in title_raw.lower():
            m = re.search(r"s[eé]ance\s*\d+.*$", title_raw, re.I)
            if m:
                title_raw = m.group(0).strip()
        title = _normalise_seance_title(title_raw)
        out.append("")
        out.append(f"### {title}")

        # (b) Extraire les 2 puces compétence + Situation/Durée/Rendu
        # On travaille sur block_lines[1:] (reste du bloc)
        rest = block_lines[1:] if len(block_lines) > 1 else []

        # Fusionner les lignes qui appartiennent à une même compétence
        # (celles qui ne commencent pas par un marqueur structurel)
        merged_items: List[str] = []
        buf = ""
        for r in rest:
            r_clean = r.strip()
            if not r_clean:
                continue
            is_struct = (
                re.match(r"^situation", r_clean, re.I) or
                re.match(r"^dur", r_clean, re.I) or
                re.match(r"^rendu", r_clean, re.I) or
                bool(re.search(r"\(Bloom\s*[:：]", r_clean, re.I)) or
                # Si la ligne ressemble à un item orphelin qui n'appartient pas à buf :
                (buf and r_clean[0].isupper() and ")" not in buf)
            )
            # Marqueur flush : parenthèse de Bloom FERMÉE dans buf
            bloom_closed_in_buf = bool(re.search(r"\(Bloom\s*[:：][^)]*\)\s*$", buf, re.I)) if buf else False
            if buf and (is_struct or bloom_closed_in_buf):
                merged_items.append(buf)
                buf = r_clean
            elif buf:
                buf = (buf.rstrip() + " " + r_clean).strip()
            else:
                buf = r_clean
        if buf:
            merged_items.append(buf)

        # ── Post-traitement merged_items ──────────────────────────────────
        # ORDRE IMPORTANT :
        # (0) Fusionner les items avec "(Bloom : ...X" FRACTIONNÉ (sans parenthèse fermante)
        #     → 2 lignes PDF : ligne 1 "(Bloom :", ligne 2 "Compréhension) 2ème compétence..."
        # (1) Fusionner les Bloom ORPHELINS (isolés sur leur item) avec item précédent
        # (2) PUIS splitter sur ΓÇó / ◆ (entre 2 compétences déjà complètes)
        # (3) Fusionner fragments mincules / fin de phrase

        # (0) Fusionner items si item contient "(Bloom :" MAIS parenthèse OUVERTE
        #     (= pas de ")" après un "Bloom :") → coller avec item suivant
        fused0: List[str] = []
        i0 = 0
        while i0 < len(merged_items):
            it0 = merged_items[i0]
            has_open_bloom = (
                bool(re.search(r"\(?Bloom\s*[:：]", it0, re.I)) and
                not bool(re.search(r"\(?Bloom\s*[:：][^)]*\)", it0, re.I))
            )
            if has_open_bloom and i0 + 1 < len(merged_items):
                # Fusionner avec suivant (contient "Niveau)" ou "Compréhension)"
                nxt = merged_items[i0 + 1]
                sep = "" if (it0.endswith(":") or it0.endswith(" ")) else " "
                combined = (it0.rstrip() + sep + nxt.lstrip()).strip()
                fused0.append(combined)
                i0 += 2
            else:
                fused0.append(it0)
                i0 += 1
        merged_items = fused0

        # (1) Si un item commence par "(Bloom" / est un bloc Bloom ORPHELIN,
        #     le fusionner AVEC l'item précédent (c'était une ligne fractionnée)
        fixed: List[str] = []
        for mi in merged_items:
            mi_clean = mi.strip()
            is_bloom_orphan = (
                mi_clean.startswith("(Bloom") or
                mi_clean.startswith("(bloom") or
                re.match(r"^\(?Bloom\s*[:：]", mi_clean, re.I) is not None
            )
            if is_bloom_orphan and fixed:
                prev = fixed[-1]
                if re.search(r"\(Bloom\s*[:：][^)]*\)\s*$", prev, re.I):
                    pass
                else:
                    if not prev.rstrip().endswith("("):
                        sep = " " if not prev.rstrip().endswith(" ") else ""
                        fixed[-1] = (prev.rstrip() + sep + mi_clean).strip()
                    else:
                        fixed[-1] = (prev.rstrip() + mi_clean).strip()
            elif is_bloom_orphan and not fixed:
                fixed.append(mi_clean)
            else:
                fixed.append(mi_clean)
        merged_items = fixed

        # (2) PUIS splitter les items contenant ΓÇó ou ◆ → plusieurs items
        expanded: List[str] = []
        for mi in merged_items:
            parts = re.split(r"\s*ΓÇó\s*|\s*◆\s*", mi)
            expanded.extend(p.strip() for p in parts if p.strip())
        merged_items = expanded

        # (3) Si un item précédent a une compétence ET l'item suivant est
        #     une continuation qui commence par un VERBE ou une minuscule (coupure ligne)
        #     → fusionner. Ex Séance 8 : "bases de / - données traditionnelles (Bloom...)"
        merged = False
        while not merged:
            merged = True
            for i in range(len(merged_items) - 1):
                a = merged_items[i].rstrip()
                b = merged_items[i + 1].lstrip()
                # a se termine par "de" / "des" / "la" / "les" / "du" / "au" / "aux" / "et"
                # ou b commence par une minuscule (sauf exceptions)
                a_tail_frag = bool(re.search(r"\s(de|des|du|la|les|le|au|aux|et|ou|à|par|pour|sur|en|dans)$", a, re.I))
                b_start_lower = b and b[0].islower()
                if a_tail_frag or b_start_lower:
                    merged_items[i] = a + " " + b
                    del merged_items[i + 1]
                    merged = False
                    break

        # (c) Collecter 2 puces compétence depuis merged_items
        puces: List[str] = []
        k_items = 0
        while k_items < len(merged_items) and len(puces) < 2:
            it = merged_items[k_items].strip()
            # Retirer préfixes bullets / puce caractères parasites
            it = re.sub(r"^\s*(?:ΓÇó|ó||•|●|▪|◦|‣|⁃|\*|➤|➢|➔|➡|▶|⇒|→|oO|[-\u2013\u2014])+\s*", "", it)

            # Stop si on tombe sur Situation (plus de puces avant)
            if it.lower().startswith("situation") or it.lower().startswith("durée") or it.lower().startswith("rendu"):
                break

            # CAS SPÉCIAL : 2 COMPÉTENCES SUR 1 LIGNE (avec ΓÇó ou ◆ entre elles)
            # Si l'item contient "(Bloom" 2 fois OU contient ΓÇó → SPLIT OBLIGATOIRE
            n_bloom = len(re.findall(r"Bloom\s*[:：]", it, re.I))
            has_delim = ("ΓÇó" in it or "◆" in it or "ΓÇô" in it)
            if (n_bloom >= 2) and len(puces) < 2:
                # Split DÉTERMINISTE :
                #   1) si contient ΓÇó / ◆ → split sur ce délimiteur
                #   2) sinon 2x "(Bloom" → trouver la position du 2ème "(Bloom" (ou "bloom")
                #      et couper juste avant (après la parenthèse fermante du premier
                #      Bloom s'il y a lieu).
                parts: List[str] = []
                if "ΓÇó" in it:
                    raw_parts = it.split("ΓÇó")
                    parts = [p.strip() for p in raw_parts if p.strip()]
                elif "◆" in it:
                    raw_parts = it.split("◆")
                    parts = [p.strip() for p in raw_parts if p.strip()]
                elif n_bloom >= 2:
                    # Trouver les positions de début de chaque "(Bloom"
                    positions = [m.start() for m in re.finditer(r"\(?Bloom\s*[:：]", it, re.I)]
                    if len(positions) >= 2:
                        # Couper juste avant la 2ème occurrence (en gardant ce qui est avant)
                        # puis ce qui est à partir de la 2ème occurrence.
                        cut_at = positions[1]
                        # Reculer jusqu'à trouver ") " ou la fin d'une phrase pour ne pas
                        # couper au milieu du "(Bloom : Niveau)" du premier.
                        back = cut_at
                        while back > 0 and it[back - 1] not in ")" and back > positions[0] + 4:
                            back -= 1
                        p1 = it[:back].strip()
                        p2 = it[back:].strip()
                        # Retirer les séparateurs résiduels "- " en tête de p2
                        p2 = re.sub(r"^[\s\-—\u2013\u2014ΓÇó◆•]+", "", p2).strip()
                        if p1:
                            parts.append(p1)
                        if p2:
                            parts.append(p2)
                if not parts:
                    # Fallback : split sur ") " suivi d'une capitale
                    parts = re.split(r"(?<=\)\s)(?=[A-ZÉÈÊÀÂÎÔÛÙÇ])", it, maxsplit=1)
                    parts = [p.strip() for p in parts if p.strip()]
                # Appliquer
                for pc in parts:
                    if len(puces) >= 2:
                        break
                    pc2 = re.sub(r"\s*\(?Bloom\s*[:：]\s*", " (Bloom : ", pc, count=1, flags=re.I)
                    if "(Bloom : " in pc2 and not pc2.rstrip().endswith(")"):
                        pc2 = pc2.rstrip() + ")"
                    # Encore un nettoyage : séparateur initial
                    pc2 = re.sub(r"^[\s\-—\u2013\u2014ΓÇó◆•]+", "", pc2).strip()
                    if pc2:
                        puces.append(pc2.strip())
                k_items += 1
                continue

            # Si l'item contient "(Bloom" mais pas la parenthèse fermée, fusionner avec le suivant
            if "(Bloom" in it or "bloom :" in it.lower() or re.search(r"\(Bloom\s*[:：]", it, re.I):
                if not re.search(r"\([^)]*\)\s*$", it) and k_items + 1 < len(merged_items):
                    nxt = merged_items[k_items + 1].strip()
                    if re.match(r"^[A-Zéèêàâîôûùç\s\:\d]*(?:\)|$)", nxt, re.I) or len(nxt) < 40:
                        it = (it.rstrip() + " " + nxt).strip()
                        k_items += 1
                # Normaliser "(Bloom" → " (Bloom : ...)"
                it = re.sub(r"\s*\(?Bloom\s*[:：]\s*", " (Bloom : ", it, count=1, flags=re.I)
                if "(Bloom : " in it and not it.rstrip().endswith(")"):
                    it = it.rstrip() + ")"
                puces.append(it.strip())
                k_items += 1
                continue

            # Sinon : compétence sans Bloom explicite mais longueur > 20 → prendre
            if len(it) > 20 and not (it.lower().startswith("situation") or it.lower().startswith("durée")):
                puces.append(it.strip())
                k_items += 1
                continue
            k_items += 1

        # Rendu puces
        for p in puces:
            # Nettoyer à nouveau les espaces multiples internes
            p_clean = re.sub(r"\s+", " ", p).strip()
            out.append(f"- {p_clean}")
        # Compléter si < 2 puces
        for _ in range(len(puces), 2):
            out.append("- Compétence non spécifiée (Bloom : Niveau)")

        # (d) Extraire Situation / Durée / Rendu
        sit: Optional[str] = None
        dur: Optional[str] = None
        rend: Optional[str] = None

        # Parcourir merged_items À PARTIR de k_items
        for mit in merged_items[k_items:]:
            x = mit.strip()
            # Cas 1 : Situation(s) d'apprentissage : VALEUR [ + Durée... + Rendu... ]
            m = re.match(r"^Situation[s]?\s*\(?s?\)?\s*d'apprentissage\s*[:：]?\s*(.*)$", x, re.I)
            if m:
                v = m.group(1).strip()
                # Sous-cas : tout collé "Cours intégré Durée : 3h Rendu : Rapport"
                m2 = re.match(r"^(.*?)\s*Durée\s*[:：]?\s*(.*)$", v, re.I)
                if m2 and m2.group(2).strip():
                    sit = m2.group(1).strip() or "Non spécifié"
                    dur_rest = m2.group(2).strip()
                    m3 = re.match(r"^(.*?)\s*Rendu[s]?\s*\(?s?\)?\s*[:：]?\s*(.*)$", dur_rest, re.I)
                    if m3 and m3.group(2).strip():
                        dur = m3.group(1).strip() or "Non spécifiée"
                        rend = m3.group(2).strip() or "Non spécifié"
                    else:
                        dur = dur_rest or "Non spécifiée"
                else:
                    sit = v or "Non spécifié"
                continue
            m = re.match(r"^Durée(?:\s*\([Hh]\))?\s*[:：]?\s*(.*)$", x, re.I)
            if m:
                v = m.group(1).strip()
                m2 = re.match(r"^(.*?)\s*Rendu[s]?\s*\(?s?\)?\s*[:：]?\s*(.*)$", v, re.I)
                if m2 and m2.group(2).strip():
                    dur = m2.group(1).strip() or "Non spécifiée"
                    rend = m2.group(2).strip() or "Non spécifié"
                else:
                    dur = v or "Non spécifiée"
                continue
            m = re.match(r"^Rendu[s]?\s*\(?s?\)?\s*[:：]?\s*(.*)$", x, re.I)
            if m:
                rend = m.group(1).strip() or "Non spécifié"
                continue
            # Valeurs orphelines (hors labels connus)
            if sit is None and len(x) < 40 and not x.lower().startswith("compétence"):
                sit = x
            elif dur is None and len(x) < 40 and not any(c.isalpha() for c in x.replace("h", "").replace("H", "").replace(":", "")):
                # Semble durée : chiffres + h
                dur = x
            elif dur is None and len(x) < 15 and re.search(r"\d", x):
                dur = x
            elif rend is None and len(x) < 160:
                rend = x

        out.append("")
        out.append(f"Situation(s) d'apprentissage : {sit or 'Non spécifié'}")
        out.append(f"Durée : {dur or 'Non spécifiée'}")
        out.append(f"Rendu(s) : {rend or 'Non spécifié'}")
        out.append("")

    out.append("")
    return out, end


# ── Section: Évaluation (tableau 8 colonnes) ─────────────────────────────────

def _build_evaluation_block(lines: List[str], start: int) -> Tuple[List[str], int]:
    out: List[str] = []
    end = _find_section_index(lines, "Références bibliographiques")
    if end < 0 or end <= start:
        end = len(lines)
    sub = [ln.strip() for ln in lines[start:end] if ln.strip()]

    cols = [
        "Compétence",
        "Oral assessment",
        "Written exam/MCQ",
        "Report/Homework",
        "Presentation",
        "TP",
        "Project",
    ]
    # La première ligne doit être les en-têtes : 7 items (colonne 1 + 6 types)
    # On détecte les mots-clés: "Compétence", "Oral", "Written|exam|MCQ", "Report|Homework",
    #                            "Presentation", "TP", "Project"
    headers_found: List[str] = []
    scan = 0
    while scan < min(10, len(sub)):
        ln = sub[scan]
        ln_low = ln.lower()
        for h in cols:
            h_low = h.lower()
            if (h_low in ln_low or
                any(seg in ln_low for seg in h_low.split())) and h not in headers_found:
                # Match exact : ajouter dans l'ordre d'apparition
                headers_found.append(h)
        if len(headers_found) >= 6:
            break
        scan += 1

    # Toujours utiliser les 7 colonnes CANONIQUES (Report/Homework parfois fractionné
    # sur 2 lignes PDF "Report/Hom" + "ework" → headers_found le rate).
    final_cols = cols
    # 7 colonnes au total : Compétence + 6 types d'évaluation
    # (Parfois "Homework" est scindé en 2 lignes "Report/Hom" + "ework" — on ignore)

    # Récupérer les compétences (8 lignes attendues)
    rows: List[List[str]] = []  # [competence, x1, x2, ..., x6]
    # Approche : on parcourt le reste des lignes (après en-tête) à partir de scan+1
    # On collecte les compétences connues (celles du tableau AA : AA1..AA8 descriptions)
    # Entre chaque compétence, on trouve un certain nombre de "X" qui remplissent
    # les cases. On construit ligne par ligne.

    remaining = sub[scan + 1:]
    # Combiner toutes les lignes en flux (texte + X) puis reconstituer.
    i = 0
    while i < len(remaining):
        tok = remaining[i]
        # Détecte compétence : phrase longue OU qui commence par un VERBE
        # (souvent tronquée "...MongoDB et ses"). Fusionner tant que suivant
        # n'est PAS un X ET que ce n'est pas une compétence suivante.
        looks_like_competence = (
            (len(tok) > 5 and not re.fullmatch(r"[xX\s]+", tok) and
             not re.fullmatch(r"\d+", tok) and
             not tok.lower() in ("oral", "written", "report", "homework",
                                 "presentation", "tp", "project", "assessment",
                                 "mcq", "exam"))
        )
        if looks_like_competence:
            desc = tok
            # Combiner avec les lignes suivantes tant que :
            #  - suivant est aussi du texte (pas X/pas chiffre)
            #  - ET suivant est COURT (< 60 car, tronqué) OU ne finit pas par un point
            j = i + 1
            # heuristique : compétences PDF ont jusqu'à ~12 mots par ligne.
            # Fusionner TOUTES les lignes non-X, non-verbe-suivant, non-trop-longues :
            while j < len(remaining):
                nxt = remaining[j]
                is_x = re.fullmatch(r"[xX\s]+", nxt) or nxt.upper() == "X" or "X" == nxt.upper().strip()
                if is_x:
                    break
                is_short_cont = len(nxt) < 80  # presque tout le temps suite tronquée
                starts_verb = bool(re.match(r"^(Définir|Expliquer|Identifier|Analyser|Évaluer|Evaluer|Utiliser|Décrire|Comparer|Appliquer|Créer|Mémoriser|Memoriser|Comprendre|Concevoir|Concevoir|Développer|Evaluer|Mettre|Produire|Réaliser)\b", nxt, re.I))
                # Si la suite est un X multiple, arrêter
                has_x_in = bool(re.fullmatch(r"[xX\s\/\\]+", nxt))
                if not has_x_in and (starts_verb and len(nxt) > 14 and nxt.endswith(".")):
                    # C'est probablement la compétence SUIVANTE
                    break
                if not has_x_in and (len(nxt) > 2 or is_short_cont):
                    # fusionner (suite de la compétence tronquée)
                    sep = " " if not (desc.endswith("-") or desc.endswith("—")) else ""
                    desc_new = (desc.rstrip() + sep + nxt).strip()
                    # Si en fusionnant on voit que ça crée un double verbe (vraie séparation), arrêter
                    n_verbs = len(re.findall(r"\b(Définir|Expliquer|Identifier|Analyser|Évaluer|Evaluer|Utiliser|Décrire|Comparer|Appliquer|Créer|Mémoriser|Memoriser|Comprendre)\b", desc_new, re.I))
                    if n_verbs > 1 and len(desc) > 40:
                        break
                    desc = desc_new
                    j += 1
                    if len(desc) > 350:
                        break
                else:
                    break
            # Collecter 7 cases (X ou "") jusqu'à la prochaine compétence
            # 7 colonnes : Compétence + Oral + Written + Report/Homework + Presentation + TP + Project
            cells = ["", "", "", "", "", "", ""]
            ci = 0
            k2 = j
            while k2 < len(remaining) and ci < 7:
                v = remaining[k2].strip()
                # Si ce n'est ni une compétence ni un X : c'est la compétence suivante
                if len(v) > 18 and not re.fullmatch(r"[xX\s]+", v):
                    break
                if re.fullmatch(r"[xX\s]+", v) or v.upper() == "X":
                    cells[ci] = "X"
                    ci += 1
                else:
                    # Peut-être "X X" sur une même ligne ?
                    x_match = re.findall(r"\b[xX]\b", v)
                    if x_match:
                        for x in x_match:
                            if ci < 7:
                                cells[ci] = "X"
                                ci += 1
                k2 += 1
            rows.append([desc] + cells)
            i = k2 if k2 > j else j
            continue
        i += 1

    out.append("")
    out.append("| " + " | ".join(final_cols) + " |")
    out.append("|" + "|".join(["---"] * len(final_cols)) + "|")
    for r in rows:
        # Compléter si le nombre de colonnes est inférieur
        while len(r) < len(final_cols):
            r.append("")
        out.append("| " + " | ".join(r[:len(final_cols)]) + " |")
    out.append("")

    return out, end


# ── Section: Références bibliographiques ──────────────────────────────────────

def _build_references_block(lines: List[str], start: int) -> Tuple[List[str], int]:
    out: List[str] = []
    sub = [ln.strip() for ln in lines[start:] if ln.strip()]

    items: List[str] = []
    buf = ""
    for s in sub:
        if not s:
            continue
        # Nouvelle référence : si on a une référence commençant par [Auteur/Année]
        # ou bien par un titre comme "Hadoop - The Definitive Guide" ou URL
        # Heuristique : nouvelle référence si buffer est plein et que
        #   - soit le buffer contient (YYYY) (année de publication)
        #   - soit c'est une URL http(s)://
        #   - soit la chaîne courante ne commence pas par une minuscule
        if buf:
            is_new = False
            m_annee = re.search(r"\(\d{4}\)", s)
            s_url = s.lower().startswith(("http://", "https://"))
            buf_url = buf.lower().startswith(("http://", "https://"))
            if buf_url and not s_url:
                is_new = True
            elif m_annee and re.search(r"\(\d{4}\)", buf):
                is_new = True
            elif not s[0].islower() and not s.startswith("(") and re.search(r"\(\d{4}\)", buf):
                is_new = True
            if is_new:
                items.append(buf)
                buf = s
            else:
                buf = (buf.rstrip() + " " + s).strip()
        else:
            buf = s
    if buf:
        items.append(buf)

    # Parfois la première ligne "Références bibliographiques" est dupliquée
    # ou accolée à la 1ère référence : "Références bibliographiques Hadoop - The Definitive Guide..."
    items = [it for it in items if it.lower().strip() != "références bibliographiques"]

    out.append("")
    for it in items:
        it_clean = re.sub(r"\s+", " ", it).strip()
        # Retirer le préfixe parasite du titre de section s'il est resté collé
        it_clean = re.sub(r"^\s*[Rr][ée][Ff][ée][Rr][Ee][Nn][Cc][Ee][Ss]\s+[Bb][Ii][Bb][Ll][Ii][Oo][Gg][Rr][Aa][Pp][Hh][Ii][Qq][Uu][Ee][Ss]?\s+", "", it_clean)
        if it_clean:
            out.append(f"- {it_clean}")
    out.append("")
    return out, len(lines)


# ── PIPELINE SPÉCIALISÉ FICHE MODULE ─────────────────────────────────────────

def _fiche_module_to_markdown(raw_lines: List[str], filename: str) -> str:
    """Génère du Markdown exactement conforme à la structure de référence."""
    out: List[str] = []

    # ── Ligne 1: Fiche Module : X
    first_line = ""
    for ln in raw_lines[:8]:
        m = re.search(r"Fiche\s*Module\s*[:：]\s*(.+)", ln, re.I)
        if m:
            first_line = f"# Fiche Module : {m.group(1).strip()}"
            break
    if not first_line:
        # Fallback si pas de ":"
        for ln in raw_lines[:5]:
            if "fiche module" in ln.lower():
                first_line = f"# {ln.strip()}"
                break
    if first_line:
        out.append(first_line)

    # ── Ligne 2: Dernière mise à jour
    for ln in raw_lines[:10]:
        if "mise à jour" in ln.lower() or "mise a jour" in ln.lower():
            m = re.search(r"Dernière\s*mise\s*[àa]\s*jour\s*[:：]?\s*(.*)", ln, re.I)
            if m:
                val = m.group(1).strip() or "___/___/______"
            else:
                val = "___/___/______"
            out.append(f"Dernière mise à jour : {val}")
            break

    # ── Tableau en-tête 2 × 6 colonnes
    hdr_lines, obj_idx = _build_header_block(raw_lines, start=0)
    out.extend(hdr_lines)

    # ════════════════════════════════════════════════════════════════════════
    # Parcours des sections connues dans l'ordre CANONIQUE
    # ════════════════════════════════════════════════════════════════════════
    section_specs: List[Tuple[str, str]] = [
        ("Objectif du module", "##"),
        ("Mode d'évaluation", "##"),
        ("Acquis d'apprentissage", "##"),
        ("Contenu détaillé", "##"),
        ("Évaluation", "##"),
        ("Références bibliographiques", "##"),
    ]

    for section_title, md_level in section_specs:
        idx = _find_section_index(raw_lines, section_title)
        if idx < 0:
            continue
        # Ajouter le titre de section
        out.append("")
        # Parfois ligne brute contient du texte accolé ; récupérer le canonical
        out.append(f"{md_level} {section_title}")
        out.append("")

        # Parser le contenu spécifique de la section
        if section_title == "Objectif du module":
            # Contenu: paragraphes jusqu'à section suivante (Mode d'évaluation)
            nxt = _find_section_index(raw_lines, "Mode d'évaluation")
            if nxt < 0:
                nxt = len(raw_lines)
            paras = [ln.strip() for ln in raw_lines[idx + 1:nxt] if ln.strip()]
            # Fusionner en un paragraphe (le PDF coupe les lignes)
            if paras:
                out.append(" ".join(paras))
                out.append("")

        elif section_title == "Mode d'évaluation":
            nxt = _find_section_index(raw_lines, "Acquis d'apprentissage")
            if nxt < 0:
                nxt = len(raw_lines)
            paras = [ln.strip() for ln in raw_lines[idx + 1:nxt] if ln.strip()]
            for p in paras:
                out.append(p)
            out.append("")

        elif section_title == "Acquis d'apprentissage":
            block, cursor = _build_aa_block(raw_lines, idx + 1)
            out.extend(block)

        elif section_title == "Contenu détaillé":
            block, cursor = _build_contenu_detaille_block(raw_lines, idx + 1)
            out.extend(block)

        elif section_title == "Évaluation":
            block, cursor = _build_evaluation_block(raw_lines, idx + 1)
            out.extend(block)

        elif section_title == "Références bibliographiques":
            block, cursor = _build_references_block(raw_lines, idx + 1)
            out.extend(block)

    # Nettoyer les lignes vides consécutives
    cleaned: List[str] = []
    empty_streak = 0
    for ln in out:
        if ln == "":
            empty_streak += 1
            if empty_streak <= 1:
                cleaned.append("")
        else:
            empty_streak = 0
            cleaned.append(ln)
    text = "\n".join(cleaned).strip() + "\n"
    return text


# ═══════════════════════════════════════════════════════════════════════════════
# PHASE 2 : PARSEUR GÉNÉRIQUE (fallback)  ← code original document_to_md.py
# ═══════════════════════════════════════════════════════════════════════════════

_HEADING_PATTERNS = [
    re.compile(r"^\s*(?:CHAPITRE|Chapitre|chapitre|CHAP|Chap|ch)\s*(?:\d+[A-Za-z]*)?\s*[:\-\.]?\s*(.+)$"),
    re.compile(r"^\s*(?:SÉANCE|Seance|Séance|seance|SEANCE|Session|session)\s*(?:\d+[A-Za-z]*)?\s*[:\-\.]?\s*(.+)$"),
    re.compile(r"^\s*(?:MODULE|Module|module|COURS|Cours|cours|PARTIE|Partie|partie)\s*(?:\d+[A-Za-z]*)?\s*[:\-\.]?\s*(.+)$"),
    re.compile(r"^\s*(?:INTRODUCTION|Introduction|introduction|CONCLUSION|Conclusion|conclusion)\s*[:\-\.]?\s*(.*)$"),
    re.compile(r"^\s*(?:Objectifs?|Objectif|OBJECTIFS?|Prérequis|Prerequis|Pré-requis|Contenu|Plan|Introduction|Conclusion|Références|References|Bibliographie|Evaluation|Évaluation|Mode d'évaluation|Mode.de.valuation|Acquis d'apprentissage|Competences|Compétences|Compétence|Competence)\s*[:\-\.]?\s*(.*)$"),
]

_SUBHEADING_PATTERNS = [
    re.compile(r"^\s*(?:\d+(?:\.\d+){0,3})\s+(.+)$"),
    re.compile(r"^\s*[A-Z]\s*[\.\)]\s+(.+)$"),
]

_BULLET_PATTERNS = [
    re.compile(r"^\s*[-•●▪◦‣⁃ΓÇó]\s+(.+)$"),
    re.compile(r"^\s*\*\s+(\S.*)$"),
    re.compile(r"^\s*[➤➢➔➡▶⇒→▪▫–—]\s+(.+)$"),
    re.compile(r"^\s*[oO]\s+(.+)$"),
]

_NUMBERED_PATTERNS = [
    re.compile(r"^\s*(\d+)\s*[\.\)]\s+(.+)$"),
    re.compile(r"^\s*\((\d+)\)\s+(.+)$"),
    re.compile(r"^\s*(\d+[A-Za-z]?)\s*[\-]\s+(.+)$"),
]

_PAGE_HEADER = re.compile(
    r"^\s*\[?(?:OCR\s*)?(?:Page|PAGE)\s*\d+\]?\s*$", re.IGNORECASE
)


def _classify_line_generic(line: str) -> str:
    s = line.rstrip()
    if not s.strip():
        return "empty"
    if _PAGE_HEADER.match(s):
        return "pagehdr"
    if re.match(r"^\s*[-=]{3,}\s*$", s):
        return "separator"
    for pat in _HEADING_PATTERNS:
        if pat.match(s):
            return "h1"
    for pat in _SUBHEADING_PATTERNS:
        if pat.match(s) and len(s.strip()) < 120 and s.strip()[-1] not in ".!?;:":
            return "h2"
    if len(s.strip()) < 90 and s.strip().isupper() and len(s.strip().split()) <= 10:
        return "h1"
    if len(s.strip()) < 110 and s.strip().istitle() and len(s.strip().split()) <= 10:
        return "h2"
    for pat in _BULLET_PATTERNS:
        if pat.match(s):
            return "bullet"
    for pat in _NUMBERED_PATTERNS:
        if pat.match(s):
            return "numbered"
    return "para"


def _clean_fragments_generic(lines: List[str]) -> List[str]:
    out: List[str] = []
    for line in lines:
        s = line.rstrip()
        s = s.replace("\x0c", "")
        s = re.sub(r"[ \t]+", " ", s)
        s = s.replace("\u200b", "")
        out.append(s)

    merged: List[str] = []
    i = 0
    while i < len(out):
        cur = out[i]
        if (
            cur.strip()
            and not _PAGE_HEADER.match(cur.strip())
            and i + 1 < len(out)
            and out[i + 1].strip()
            and len(cur.strip()) < 50
            and len(out[i + 1].strip()) < 50
            and not cur.strip().endswith((".", ":", ";", "!", "?"))
            and not out[i + 1].strip()[0].islower()
            and not any(
                p.match(cur.strip()) or p.match(out[i + 1].strip())
                for p in _BULLET_PATTERNS + _NUMBERED_PATTERNS
            )
        ):
            candidate = cur.strip() + " " + out[i + 1].strip()
            if len(candidate) <= 130:
                merged.append(candidate)
                i += 2
                continue
        merged.append(cur)
        i += 1
    return merged


def raw_text_to_markdown(raw: str) -> str:
    """Parseur générique."""
    if not raw or not raw.strip():
        return ""

    raw_lines = raw.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    lines = _clean_fragments_generic(raw_lines)

    md_lines: List[str] = []
    numbered_stack: Dict[int, int] = {}

    h1_count = 0

    for line in lines:
        s = line.rstrip()
        t = _classify_line_generic(s)
        stripped = s.strip()

        if t == "empty":
            md_lines.append("")
            continue
        if t == "pagehdr":
            md_lines.append("")
            continue
        if t == "separator":
            md_lines.append("")
            md_lines.append("---")
            md_lines.append("")
            continue

        if t == "h1":
            h1_count += 1
            title_text = stripped
            for pat in _HEADING_PATTERNS:
                m = pat.match(stripped)
                if m and m.group(1).strip():
                    title_text = m.group(1).strip()
                    break
            level = "#" if h1_count <= 4 else "##"
            md_lines.append("")
            md_lines.append(f"{level} {title_text}")
            md_lines.append("")
            continue

        if t == "h2":
            title_text = stripped
            m = _SUBHEADING_PATTERNS[0].match(stripped)
            if m and m.group(1).strip():
                title_text = m.group(1).strip()
            md_lines.append("")
            md_lines.append(f"### {title_text}")
            md_lines.append("")
            continue

        if t == "bullet":
            for pat in _BULLET_PATTERNS:
                m = pat.match(s)
                if m:
                    txt = m.group(1).strip()
                    indent = min(2, (len(s) - len(s.lstrip())) // 4)
                    prefix = "  " * indent + "- "
                    md_lines.append(f"{prefix}{txt}")
                    break
            continue

        if t == "numbered":
            num_val = 1
            txt = stripped
            for pat in _NUMBERED_PATTERNS:
                m = pat.match(s)
                if m:
                    try:
                        num_val = int(re.sub(r"\D", "", m.group(1))) or 1
                    except ValueError:
                        num_val = 1
                    txt = m.group(2).strip() if m.lastindex >= 2 else txt
                    break
            indent = min(2, (len(s) - len(s.lstrip())) // 4)
            key = indent
            numbered_stack[key] = numbered_stack.get(key, 0) + 1
            prefix = "  " * indent + f"{num_val}. "
            md_lines.append(f"{prefix}{txt}")
            continue

        md_lines.append(stripped)

    compact: List[str] = []
    prev_empty = False
    for ln in md_lines:
        if ln == "":
            if prev_empty:
                continue
            prev_empty = True
        else:
            prev_empty = False
        compact.append(ln)
    text = "\n".join(compact).strip() + "\n"
    return text


# ═══════════════════════════════════════════════════════════════════════════════
# POINT D'ENTRÉE PUBLIC
# ═══════════════════════════════════════════════════════════════════════════════

def document_file_to_markdown(
    file_path: str,
    file_bytes: Optional[bytes] = None,
) -> Tuple[str, Dict]:
    path = Path(file_path)
    extension = path.suffix.lower()

    supported = {".pdf", ".docx", ".doc", ".pptx", ".ppt", ".txt", ".md", ".markdown", ".rtf"}
    if extension not in supported:
        raise ValueError(f"Format non supporté pour traduction : {extension}")

    raw = ""
    if extension in {".md", ".markdown", ".txt"} and file_bytes is None:
        raw = Path(file_path).read_text(encoding="utf-8", errors="replace")
    elif extension in {".md", ".markdown", ".txt"} and file_bytes is not None:
        raw = file_bytes.decode("utf-8", errors="replace")
    else:
        raw = _extract_raw(str(path), from_bytes=file_bytes)

    # Détection du type de document
    raw_lines = _split_lines(raw)

    md: str
    if extension in {".pdf", ".docx", ".doc", ".pptx", ".ppt"} and _detect_fiche_module(raw_lines):
        md = _fiche_module_to_markdown(raw_lines, path.name)
    else:
        md = raw_text_to_markdown(raw)

    h_count = len(re.findall(r"^#{1,4}\s+", md, re.MULTILINE))
    table_count = len(re.findall(r"^\|.*\|\s*$", md, re.MULTILINE)) // 2

    meta = {
        "filename": path.name,
        "extension": extension,
        "chars_raw": len(raw),
        "chars_md": len(md),
        "headings_count": h_count,
        "tables_count": table_count,
        "has_structure": h_count >= 2,
        "fiche_module_detected": _detect_fiche_module(raw_lines),
    }
    return md, meta


if __name__ == "__main__":
    import sys
    test_files = [
        "data/fiche_module_big_data.pdf",
        "data/big_data/Fiche module Advanced bigdata.pdf",
        "data/big_data/ch2_hadoop.pdf",
        "data/securité/Chapitre_6-25_26.pptx",
    ]
    root = Path(__file__).resolve().parent.parent
    for f_str in test_files:
        fp = root / f_str
        if not fp.exists():
            print(f"Skip (introuvable) : {f_str}")
            continue
        try:
            md, meta = document_file_to_markdown(str(fp))
            print()
            print("=" * 60)
            print(f"Fichier : {f_str}")
            print(f"  Métadonnées : {meta}")
            print("=" * 60)
            print(md[:2000])
        except Exception as e:
            import traceback
            traceback.print_exc()
            print(f"[ERREUR] {f_str} : {e}")
