"""
app/template_renderer.py
========================
Traduit les champs textuels extraits d'une fiche module FR
puis injecte les données dans le template HTML Jinja2 officiel
et génère le PDF final.

Pipeline :
  extract_fiche_data()  →  translate_fiche_data()  →  render_html()  →  html_to_pdf()

Dépendances :
  - jinja2       : moteur de templates
  - weasyprint   : rendu HTML → PDF  (fallback : reportlab via md_pdf_generator)
"""

import io
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from jinja2 import Environment, FileSystemLoader, select_autoescape
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH

from .ollama_service import ask_ollama

# ── Chemins ────────────────────────────────────────────────────────────────────
_TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
_LOGO_CANDIDATES = [
    Path(__file__).resolve().parent.parent / "frontend" / "esprit logo.png",
    Path(__file__).resolve().parent.parent / "frontend" / "src" / "assets" / "esprit-logo.png",
]


def _find_logo_path() -> str:
    """Retourne le chemin absolu du logo ESPRIT, ou '' si introuvable."""
    for p in _LOGO_CANDIDATES:
        if p.exists():
            # WeasyPrint accepte les URLs file:///
            return p.as_uri()
    return ""


# ═══════════════════════════════════════════════════════════════════════════════
# TRADUCTION DES CHAMPS TEXTUELS
# ═══════════════════════════════════════════════════════════════════════════════

# Map statique pour les labels récurrents — évite des appels LLM inutiles
_STATIC_MAP: Dict[str, str] = {
    "Cours intégré": "Integrated Lecture",
    "Cours integre": "Integrated Lecture",
    "Travaux pratiques": "Practical Work",
    "Non spécifié": "Not specified",
    "Non spécifiée": "Not specified",
    "Non spécifiés": "Not specified",
    "": "",
}

_BLOOM_LEVEL_MAP: Dict[str, str] = {
    "1": "1",
    "2": "2",
    "3": "3",
    "4": "4",
    "5": "5",
    "6": "6",
}


def _static_translate(text: str) -> Optional[str]:
    t = text.strip()
    if t in _STATIC_MAP:
        return _STATIC_MAP[t]
    if not t:
        return t
    return None


def _batch_translate(texts: List[str]) -> List[str]:
    """
    Traduit une liste de textes FR→EN en un seul appel LLM.
    Retourne une liste de même longueur.
    """
    if not texts:
        return []

    numbered = "\n".join(f"{i+1}. {t}" for i, t in enumerate(texts))
    prompt = (
        "Translate the following French academic texts to English. "
        "Keep technical terms, codes (AA1, ECTS, HE, etc.), numbers, dates, and "
        "formatting intact. Use standard academic English.\n"
        "Output ONLY the numbered translations in the same order, "
        "one per line: '1. <translation>', '2. <translation>', etc.\n\n"
        f"{numbered}"
    )

    try:
        raw = ask_ollama(prompt)
    except Exception as exc:
        print(f"[template_renderer] LLM error: {exc}")
        return texts  # fallback: keep originals

    results: List[Optional[str]] = [None] * len(texts)
    for line in raw.strip().splitlines():
        m = re.match(r"^(\d+)[.)]\s*(.*)", line.strip())
        if m:
            idx = int(m.group(1)) - 1
            if 0 <= idx < len(texts):
                results[idx] = m.group(2).strip()

    # Fallback for any None
    return [results[i] if results[i] else texts[i] for i in range(len(texts))]


def translate_fiche_data(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Traduit tous les champs textuels de `data` du français vers l'anglais.
    Les champs structurels (codes, chiffres, booléens) sont laissés intacts.

    Args:
        data : dict produit par fiche_extractor.extract_fiche_data()

    Returns:
        dict avec les mêmes clés mais les textes en anglais
    """
    out = dict(data)

    # ── 1. Champs texte simples à traduire ────────────────────────────────────
    SIMPLE_TEXT_FIELDS = ["objective"]
    texts_to_translate: List[str] = []
    field_indices: Dict[str, int] = {}

    for f in SIMPLE_TEXT_FIELDS:
        val = out.get(f, "")
        st = _static_translate(val)
        if st is not None:
            out[f] = st
        else:
            field_indices[f] = len(texts_to_translate)
            texts_to_translate.append(val)

    # ── 2. Learning outcomes ─────────────────────────────────────────────────
    lo_text_indices: List[int] = []
    for lo in out.get("learning_outcomes", []):
        st = _static_translate(lo.get("text", ""))
        if st is not None:
            lo["text"] = st
        else:
            lo_text_indices.append(len(texts_to_translate))
            texts_to_translate.append(lo.get("text", ""))

    # ── 3. Chapters ──────────────────────────────────────────────────────────
    chapter_title_indices: List[int] = []
    chapter_situation_indices: List[int] = []
    chapter_output_indices: List[int] = []
    chapter_obj_ranges: List[tuple] = []  # (start, end) indices in texts_to_translate

    for ch in out.get("chapters", []):
        # Title
        st = _static_translate(ch.get("title", ""))
        if st is not None:
            ch["title"] = st
        else:
            chapter_title_indices.append(len(texts_to_translate))
            texts_to_translate.append(ch.get("title", ""))

        # Situation
        st = _static_translate(ch.get("situation", ""))
        if st is not None:
            ch["situation"] = st
        else:
            chapter_situation_indices.append(len(texts_to_translate))
            texts_to_translate.append(ch.get("situation", ""))

        # Output / deliverable
        st = _static_translate(ch.get("output", ""))
        if st is not None:
            ch["output"] = st
        else:
            chapter_output_indices.append(len(texts_to_translate))
            texts_to_translate.append(ch.get("output", ""))

        # Objectives
        objs = ch.get("objectives", [])
        start = len(texts_to_translate)
        for obj in objs:
            st = _static_translate(obj)
            if st is not None:
                # Will be replaced inline after translation
                texts_to_translate.append(None)  # placeholder — won't be sent
            else:
                texts_to_translate.append(obj)
        chapter_obj_ranges.append((start, len(texts_to_translate)))

    # ── 4. Evaluation — only competence text ────────────────────────────────
    eval_comp_indices: List[int] = []
    for ev in out.get("evaluation", []):
        st = _static_translate(ev.get("competence", ""))
        if st is not None:
            ev["competence"] = st
        else:
            eval_comp_indices.append(len(texts_to_translate))
            texts_to_translate.append(ev.get("competence", ""))

    # ── 5. References ────────────────────────────────────────────────────────
    ref_indices: List[int] = []
    for ref in out.get("references", []):
        st = _static_translate(ref)
        if st is not None:
            ref_indices.append(None)
        else:
            ref_indices.append(len(texts_to_translate))
            texts_to_translate.append(ref)

    # ── 6. Batch translate everything at once ────────────────────────────────
    # Filter out None placeholders
    real_texts = [t for t in texts_to_translate if t is not None]
    real_indices = [i for i, t in enumerate(texts_to_translate) if t is not None]

    if real_texts:
        translated_real = _batch_translate(real_texts)
        # Map back
        full_translated: List[Optional[str]] = [None] * len(texts_to_translate)
        for ri, translated_val in zip(real_indices, translated_real):
            full_translated[ri] = translated_val
    else:
        full_translated = [None] * len(texts_to_translate)

    def _get(idx: Optional[int], original: str) -> str:
        if idx is None:
            return original
        val = full_translated[idx]
        return val if val else original

    # ── 7. Reapply translations ───────────────────────────────────────────────

    # Simple fields
    for f in SIMPLE_TEXT_FIELDS:
        if f in field_indices:
            out[f] = _get(field_indices[f], out[f])

    # Learning outcomes
    lo_iter = iter(lo_text_indices)
    for lo in out.get("learning_outcomes", []):
        if lo.get("text", "") not in _STATIC_MAP:
            idx = next(lo_iter, None)
            lo["text"] = _get(idx, lo.get("text", ""))
        # Translate level label
        lo["level"] = _BLOOM_LEVEL_MAP.get(str(lo.get("level", "")), lo.get("level", ""))

    # Chapters
    ti_iter = iter(chapter_title_indices)
    si_iter = iter(chapter_situation_indices)
    oi_iter = iter(chapter_output_indices)
    obj_range_iter = iter(chapter_obj_ranges)

    for ch in out.get("chapters", []):
        if ch.get("title", "") not in _STATIC_MAP:
            ch["title"] = _get(next(ti_iter, None), ch.get("title", ""))
        if ch.get("situation", "") not in _STATIC_MAP:
            ch["situation"] = _get(next(si_iter, None), ch.get("situation", ""))
        if ch.get("output", "") not in _STATIC_MAP:
            ch["output"] = _get(next(oi_iter, None), ch.get("output", ""))

        obj_start, obj_end = next(obj_range_iter, (0, 0))
        new_objs = []
        for k, obj in enumerate(ch.get("objectives", [])):
            flat_idx = obj_start + k
            new_objs.append(_get(flat_idx, obj))
        ch["objectives"] = new_objs

    # Evaluation
    ev_iter = iter(eval_comp_indices)
    for ev in out.get("evaluation", []):
        if ev.get("competence", "") not in _STATIC_MAP:
            ev["competence"] = _get(next(ev_iter, None), ev.get("competence", ""))

    # References
    new_refs = []
    for ref, ri in zip(out.get("references", []), ref_indices):
        new_refs.append(_get(ri, ref))
    out["references"] = new_refs

    return out


# ═══════════════════════════════════════════════════════════════════════════════
# RENDU HTML
# ═══════════════════════════════════════════════════════════════════════════════

def render_html(data: Dict[str, Any]) -> str:
    """
    Remplit le template HTML Jinja2 avec les données (déjà traduites).

    Returns:
        Chaîne HTML complète prête à être convertie en PDF.
    """
    env = Environment(
        loader=FileSystemLoader(str(_TEMPLATES_DIR)),
        autoescape=select_autoescape(["html"]),
    )
    template = env.get_template("fiche_module_en.html")

    # Ajouter le chemin du logo
    context = dict(data)
    context.setdefault("logo_path", _find_logo_path())

    return template.render(**context)


def _docx_set_margins(doc: Document) -> None:
    for section in doc.sections:
        section.top_margin = Cm(1.5)
        section.bottom_margin = Cm(1.5)
        section.left_margin = Cm(2)
        section.right_margin = Cm(2)


def _docx_add_section_title(doc: Document, title: str) -> None:
    p = doc.add_paragraph()
    run = p.add_run(title)
    run.bold = True
    run.font.size = Pt(13)
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT


def _docx_add_paragraph_lines(doc: Document, text: str, bullet: bool = False) -> None:
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith('- '):
            doc.add_paragraph(line[2:], style='List Bullet')
        else:
            if bullet:
                doc.add_paragraph(line, style='List Bullet')
            else:
                doc.add_paragraph(line)


def _docx_safe_text(value: str) -> str:
    return value.strip() if isinstance(value, str) else ''


def render_translated_fiche_docx(raw_text: str, file_path: Optional[str] = None) -> bytes:
    from .fiche_extractor import extract_fiche_data

    data = extract_fiche_data(raw_text, file_path)
    translated = translate_fiche_data(data)

    doc = Document()
    _docx_set_margins(doc)

    module_name = _docx_safe_text(translated.get('module_name', 'Module')) or 'Module'
    title_para = doc.add_heading(f'Module Sheet : {module_name}', level=1)
    for run in title_para.runs:
        run.bold = True

    doc.add_paragraph('Last update: ___/___/______')
    doc.add_paragraph()

    objective = _docx_safe_text(translated.get('objective', ''))
    _docx_add_section_title(doc, 'Module Objective')
    if objective:
        _docx_add_paragraph_lines(doc, objective)
    else:
        doc.add_paragraph('No objective extracted.')
    doc.add_paragraph()

    _docx_add_section_title(doc, 'Assessment Mode')
    eval_entries = translated.get('evaluation', [])
    if eval_entries:
        headers = ['Competence', 'Oral assessment', 'Written exam/MCQ', 'Report/Homework', 'Presentation', 'TP', 'Project']
        table = doc.add_table(rows=1, cols=len(headers))
        for col, header in enumerate(headers):
            cell = table.rows[0].cells[col]
            cell.text = header
        for entry in eval_entries:
            row = table.add_row().cells
            row[0].text = _docx_safe_text(entry.get('competence', ''))
            for idx, key in enumerate(['oral', 'written', 'homework', 'presentation', 'tp', 'project'], start=1):
                row[idx].text = 'X' if any(key in e.lower() for e in entry.get('evaluations', [])) else ''
    else:
        doc.add_paragraph('No assessment mode extracted.')
    doc.add_paragraph()

    _docx_add_section_title(doc, 'Learning Outcomes')
    learning_outcomes = translated.get('learning_outcomes', [])
    if learning_outcomes:
        for lo in learning_outcomes:
            code = _docx_safe_text(lo.get('code', ''))
            text = _docx_safe_text(lo.get('text', ''))
            level = _docx_safe_text(str(lo.get('level', '')))
            if code:
                p = doc.add_paragraph(style='List Bullet')
                run = p.add_run(f'{code}: ')
                run.bold = True
                run.add_text(text + (f' (Level {level})' if level else ''))
            else:
                doc.add_paragraph(text, style='List Bullet')
    else:
        doc.add_paragraph('No learning outcomes extracted.')
    doc.add_paragraph()

    chapters = translated.get('chapters', [])
    if chapters:
        for index, ch in enumerate(chapters, start=1):
            session = ch.get('session') or str(index)
            title = _docx_safe_text(ch.get('title', ''))
            header = f'Session {session} – Chapter {index}'
            if title:
                header = f'{header} : {title}'
            _docx_add_section_title(doc, header)

            objectives = ch.get('objectives', [])
            if objectives:
                for obj in objectives:
                    doc.add_paragraph(_docx_safe_text(obj), style='List Bullet')
            else:
                doc.add_paragraph('No objectives extracted.')

            details = [
                ('Situation(s)', ch.get('situation', '')),
                ('Duration', ch.get('duration', '')),
                ('Output', ch.get('output', '')),
            ]
            for label, value in details:
                if _docx_safe_text(value):
                    p = doc.add_paragraph()
                    run = p.add_run(f'{label}: ')
                    run.bold = True
                    run.add_text(_docx_safe_text(value))
            doc.add_paragraph()
    else:
        _docx_add_section_title(doc, 'Sessions')
        doc.add_paragraph('No chapter/session information extracted.')
        doc.add_paragraph()

    _docx_add_section_title(doc, 'Bibliographic References')
    references = translated.get('references', [])
    if references:
        for ref in references:
            doc.add_paragraph(_docx_safe_text(ref), style='List Bullet')
    else:
        doc.add_paragraph('No bibliographic references extracted.')

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ═══════════════════════════════════════════════════════════════════════════════
# CONVERSION DATA DICT → PDF  (reportlab natif — aucune dépendance GTK/xhtml2pdf)
# ═══════════════════════════════════════════════════════════════════════════════

def data_to_pdf(data: Dict[str, Any]) -> bytes:
    """
    Génère le PDF de la fiche module anglaise directement depuis le dict
    de données (déjà traduit) via reportlab.

    Reproduit fidèlement la structure du template HTML :
      - En-tête avec logo + titre + date
      - Tableaux métadonnées (2 lignes)
      - Section Module Objective
      - Section Assessment Mode
      - Tableau Learning Outcomes
      - Blocs Session (contenu détaillé)
      - Tableau Assessment croisé
      - Références bibliographiques

    reportlab est déjà installé dans le projet — aucune dépendance système
    supplémentaire n'est requise.
    """
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT
    from reportlab.platypus import (
        SimpleDocTemplate, Table, TableStyle, Paragraph,
        Spacer, Image, HRFlowable, KeepTogether,
    )

    # ── Couleurs ───────────────────────────────────────────────────────────────
    RED       = colors.HexColor("#C20000")
    WHITE     = colors.white
    LIGHT_GREY = colors.HexColor("#f2f2f2")
    MID_GREY  = colors.HexColor("#e8e8e8")
    DARK      = colors.HexColor("#111111")
    BORDER    = colors.HexColor("#666666")

    # ── Marges & largeur utile ────────────────────────────────────────────────
    LEFT_M = RIGHT_M = 18 * mm
    TOP_M  = BOTTOM_M = 14 * mm
    PAGE_W = A4[0] - LEFT_M - RIGHT_M   # ~174 mm

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=LEFT_M, rightMargin=RIGHT_M,
        topMargin=TOP_M,   bottomMargin=BOTTOM_M,
    )

    # ── Styles de texte ────────────────────────────────────────────────────────
    base = getSampleStyleSheet()

    def _style(name, **kw) -> ParagraphStyle:
        return ParagraphStyle(name, parent=base["Normal"], **kw)

    normal    = _style("RNormal",   fontSize=9,  leading=12)
    small     = _style("RSmall",    fontSize=8,  leading=10, textColor=colors.HexColor("#444"))
    bold9     = _style("RBold9",    fontSize=9,  leading=12, fontName="Helvetica-Bold")
    white_bold= _style("RWB",       fontSize=10, leading=13, fontName="Helvetica-Bold",
                        textColor=WHITE)
    white_sm  = _style("RWSm",      fontSize=8.5,leading=11, fontName="Helvetica-Bold",
                        textColor=WHITE, alignment=TA_CENTER)
    title_h1  = _style("RTH1",      fontSize=16, leading=20, fontName="Helvetica-Bold",
                        textColor=DARK, alignment=TA_CENTER)
    subtitle  = _style("RSub",      fontSize=10, leading=13, textColor=colors.HexColor("#333"),
                        alignment=TA_CENTER)
    right_sm  = _style("RRight",    fontSize=8,  leading=10, textColor=colors.HexColor("#666"),
                        alignment=TA_RIGHT)
    section_h = _style("RSec",      fontSize=10, leading=13, fontName="Helvetica-Bold",
                        textColor=WHITE)
    sess_h    = _style("RSess",     fontSize=9.5,leading=12, fontName="Helvetica-Bold")
    bullet_s  = _style("RBul",      fontSize=8.5,leading=11, leftIndent=8*mm,
                        firstLineIndent=-4*mm)
    italic_sm = _style("RItal",     fontSize=8,  leading=10, fontName="Helvetica-Oblique",
                        textColor=colors.HexColor("#555"))
    center9   = _style("RCen9",     fontSize=9,  leading=12, alignment=TA_CENTER)

    # ── Helper: barre rouge de section ────────────────────────────────────────
    def _red_bar(text: str) -> Table:
        p = Paragraph(text, section_h)
        t = Table([[p]], colWidths=[PAGE_W])
        t.setStyle(TableStyle([
            ("BACKGROUND", (0,0),(-1,-1), RED),
            ("TOPPADDING",    (0,0),(-1,-1), 5),
            ("BOTTOMPADDING", (0,0),(-1,-1), 5),
            ("LEFTPADDING",   (0,0),(-1,-1), 7),
        ]))
        return t

    # ── Helper: tableau avec en-tête rouge ────────────────────────────────────
    def _table(headers: List[str], rows: List[List[str]],
               col_widths: List[float] = None) -> Table:
        if col_widths is None:
            col_widths = [PAGE_W / len(headers)] * len(headers)

        h_row = [Paragraph(h, white_sm) for h in headers]
        data_rows = []
        for r in rows:
            data_rows.append([
                Paragraph(str(c) if c else "", normal) for c in r
            ])

        all_rows = [h_row] + data_rows
        t = Table(all_rows, colWidths=col_widths, repeatRows=1)
        style_cmds = [
            ("BACKGROUND",    (0,0), (-1,0),  RED),
            ("TEXTCOLOR",     (0,0), (-1,0),  WHITE),
            ("GRID",          (0,0), (-1,-1), 0.4, BORDER),
            ("VALIGN",        (0,0), (-1,-1), "TOP"),
            ("TOPPADDING",    (0,0), (-1,-1), 4),
            ("BOTTOMPADDING", (0,0), (-1,-1), 4),
            ("LEFTPADDING",   (0,0), (-1,-1), 5),
        ]
        # Alternating row shading
        for ri in range(1, len(all_rows)):
            if ri % 2 == 0:
                style_cmds.append(("BACKGROUND", (0,ri), (-1,ri), LIGHT_GREY))
        t.setStyle(TableStyle(style_cmds))
        return t

    # ── Helper: zone de texte bordée ──────────────────────────────────────────
    def _box(paragraphs: list) -> Table:
        content = [[p] for p in paragraphs]
        # Flatten into single cell
        t = Table([[paragraphs[0] if len(paragraphs)==1
                    else Paragraph(" ".join(
                        p.text if hasattr(p,"text") else str(p)
                        for p in paragraphs), normal)]],
                  colWidths=[PAGE_W])
        t.setStyle(TableStyle([
            ("BOX",           (0,0), (-1,-1), 0.5, BORDER),
            ("TOPPADDING",    (0,0), (-1,-1), 6),
            ("BOTTOMPADDING", (0,0), (-1,-1), 6),
            ("LEFTPADDING",   (0,0), (-1,-1), 8),
            ("RIGHTPADDING",  (0,0), (-1,-1), 8),
        ]))
        return t

    elements = []

    # ══ 1. LAST UPDATE  (bold, 16 pt, comme .header-date) ══════════════════════
    last_update = data.get("last_update") or "___ / ___ / ______"
    # Format identique au HTML : "Last update :  ___ / ___ / ______"
    lu_style = _style("RLU", fontSize=13, leading=17, fontName="Helvetica-Bold")
    elements.append(Paragraph(f"Last update :  {last_update}", lu_style))
    elements.append(Spacer(1, 6*mm))

    # ══ 2. TABLEAU CODE / HE / HNE / ECTS  (en-têtes rouges, valeurs vides) ══
    # Les valeurs sont laissées vides — l'utilisateur les remplit manuellement.
    # Le code extrait par OCR est souvent inexact ; on préfère des cellules vides propres.

    col_w4 = PAGE_W / 4
    code_table = Table(
        [
            # Ligne en-tête rouge
            [Paragraph("Code", white_sm),
             Paragraph("HE",   white_sm),
             Paragraph("HNE",  white_sm),
             Paragraph("ECTS", white_sm)],
            # Ligne valeurs — vide (à remplir manuellement)
            [Paragraph("", normal),
             Paragraph("", normal),
             Paragraph("", normal),
             Paragraph("", normal)],
        ],
        colWidths=[col_w4] * 4,
    )
    code_table.setStyle(TableStyle([
        ("BACKGROUND",    (0, 0), (-1, 0),  RED),
        ("TEXTCOLOR",     (0, 0), (-1, 0),  WHITE),
        ("FONTNAME",      (0, 0), (-1, 0),  "Helvetica-Bold"),
        ("FONTSIZE",      (0, 0), (-1, 0),  12),
        ("ALIGN",         (0, 0), (-1, 0),  "LEFT"),
        ("GRID",          (0, 0), (-1, -1), 0.6, BORDER),
        ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING",    (0, 0), (-1, -1), 9),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
        ("LEFTPADDING",   (0, 0), (-1, -1), 10),
    ]))
    elements.append(code_table)
    elements.append(Spacer(1, 6*mm))

    # ══ 3. TABLEAU MANAGER / TEACHERS / PEDAGOGICAL UNIT  (.module-table label rouge) ══
    # Colonne gauche = label rouge gras (260 px → ~69 mm), colonne droite = valeur

    RED_LABEL = _style("RRedLbl", fontSize=10, leading=13,
                        fontName="Helvetica-Bold",
                        textColor=RED)

    LABEL_W = 69 * mm
    VALUE_W = PAGE_W - LABEL_W

    def _kv_table(rows_data: List[tuple]) -> Table:
        """Crée un tableau label(rouge)/valeur avec bordures noires.
        La colonne valeur est toujours affichée vide (à remplir manuellement).
        """
        rows = [
            [Paragraph(lbl, RED_LABEL), Paragraph("", normal)]
            for lbl, _val in rows_data
        ]
        t = Table(rows, colWidths=[LABEL_W, VALUE_W])
        t.setStyle(TableStyle([
            ("GRID",          (0, 0), (-1, -1), 0.6, BORDER),
            ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING",    (0, 0), (-1, -1), 10),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
            ("LEFTPADDING",   (0, 0), (-1, -1), 10),
            ("RIGHTPADDING",  (0, 0), (-1, -1), 8),
        ]))
        return t

    # Table 1 : Module Manager / Teachers-Instructors / Pedagogical Unit
    meta_table1 = _kv_table([
        ("Module Manager",       data.get("responsable", "")),
        ("Teachers \u2013 Instructors", data.get("enseignants", "")),
        ("Pedagogical Unit",     data.get("unite_pedagogique", "")),
    ])
    elements.append(meta_table1)
    elements.append(Spacer(1, 6*mm))

    # Table 2 : Teaching Unit / Prerequisites / Levels and Options
    meta_table2 = _kv_table([
        ("Teaching Unit",      data.get("unite_enseignement", "")),
        ("Prerequisites",      data.get("prerequis", "")),
        ("Levels and Options", data.get("niveaux", "")),
    ])
    elements.append(meta_table2)
    elements.append(Spacer(1, 6*mm))

    # ══ 3. MODULE OBJECTIVE ════════════════════════════════════════════════════
    elements.append(_red_bar("Module Objective"))
    obj_text = data.get("objective") or "—"
    obj_table = Table([[Paragraph(obj_text, normal)]], colWidths=[PAGE_W])
    obj_table.setStyle(TableStyle([
        ("BOX",           (0,0),(-1,-1), 0.5, BORDER),
        ("TOPPADDING",    (0,0),(-1,-1), 6),
        ("BOTTOMPADDING", (0,0),(-1,-1), 6),
        ("LEFTPADDING",   (0,0),(-1,-1), 8),
        ("RIGHTPADDING",  (0,0),(-1,-1), 8),
    ]))
    elements.append(obj_table)
    elements.append(Spacer(1, 3*mm))

    # ══ 4. ASSESSMENT MODE ═════════════════════════════════════════════════════
    elements.append(_red_bar("Assessment Mode"))
    mode_sentence = _style("RModeSentence", fontSize=10, leading=14)
    mode_table = Table(
        [[Paragraph("The average for this module is calculated as follows:", mode_sentence)]],
        colWidths=[PAGE_W],
    )
    mode_table.setStyle(TableStyle([
        ("BOX",           (0,0),(-1,-1), 0.5, BORDER),
        ("TOPPADDING",    (0,0),(-1,-1), 10),
        ("BOTTOMPADDING", (0,0),(-1,-1), 30),
        ("LEFTPADDING",   (0,0),(-1,-1), 8),
        ("RIGHTPADDING",  (0,0),(-1,-1), 8),
    ]))
    elements.append(mode_table)
    elements.append(Spacer(1, 3*mm))

    # ══ 5. LEARNING OUTCOMES ═══════════════════════════════════════════════════
    elements.append(_red_bar("Learning Outcomes"))
    elements.append(Paragraph(
        "Upon successful completion of this module, the student will be able to:",
        italic_sm,
    ))
    elements.append(Spacer(1, 1*mm))

    lo_data = data.get("learning_outcomes", [])
    lo_rows = [[lo.get("code",""), lo.get("text",""), lo.get("level","")]
               for lo in lo_data]
    if not lo_rows:
        lo_rows = [["—", "No learning outcomes extracted.", "—"]]
    lo_table = _table(
        ["Code", "Learning Outcome", "Level (*)"],
        lo_rows,
        col_widths=[16*mm, PAGE_W - 16*mm - 22*mm, 22*mm],
    )
    elements.append(lo_table)
    elements.append(Paragraph(
        "* (1: Remember, 2: Understand, 3: Apply, 4: Analyze, 5: Evaluate, 6: Create)",
        italic_sm,
    ))
    elements.append(Spacer(1, 3*mm))

    # ══ 6. DETAILED CONTENT ════════════════════════════════════════════════════
    elements.append(_red_bar("Detailed Content"))
    elements.append(Spacer(1, 1*mm))

    chapters = data.get("chapters", [])
    if not chapters:
        elements.append(Paragraph("No sessions extracted.", italic_sm))
    else:
        for ch in chapters:
            sess_num   = ch.get("session", "")
            sess_title = ch.get("title", "")
            header_txt = f"Session {sess_num}" + (f" — {sess_title}" if sess_title else "")

            # Session header (grey bar)
            sess_header_p = Paragraph(header_txt, sess_h)
            sess_hdr_table = Table([[sess_header_p]], colWidths=[PAGE_W])
            sess_hdr_table.setStyle(TableStyle([
                ("BACKGROUND",    (0,0),(-1,-1), MID_GREY),
                ("TOPPADDING",    (0,0),(-1,-1), 4),
                ("BOTTOMPADDING", (0,0),(-1,-1), 4),
                ("LEFTPADDING",   (0,0),(-1,-1), 7),
                ("BOX",           (0,0),(-1,-1), 0.4, BORDER),
            ]))

            # Objectives
            obj_items = []
            for obj in ch.get("objectives", []):
                obj_items.append(
                    Paragraph(f"• {obj}", bullet_s)
                )
            if not obj_items:
                obj_items = [Paragraph("No objectives extracted.", italic_sm)]

            # Meta table (Situation / Duration / Deliverable)
            sit = ch.get("situation") or "Not specified"
            dur = ch.get("duration")  or "Not specified"
            out_ = ch.get("output")   or "Not specified"
            meta_t = Table(
                [
                    [Paragraph("<b>Learning Situation(s)</b>", bold9), Paragraph(sit, normal)],
                    [Paragraph("<b>Duration</b>", bold9),              Paragraph(dur, normal)],
                    [Paragraph("<b>Deliverable(s)</b>", bold9),        Paragraph(out_, normal)],
                ],
                colWidths=[45*mm, PAGE_W - 45*mm],
            )
            meta_t.setStyle(TableStyle([
                ("GRID",          (0,0),(-1,-1), 0.4, colors.HexColor("#cccccc")),
                ("BACKGROUND",    (0,0),(0,-1),  LIGHT_GREY),
                ("TOPPADDING",    (0,0),(-1,-1), 3),
                ("BOTTOMPADDING", (0,0),(-1,-1), 3),
                ("LEFTPADDING",   (0,0),(-1,-1), 5),
            ]))

            block_items = [sess_hdr_table, Spacer(1, 1*mm)] + obj_items + [Spacer(1,2*mm), meta_t]
            block_table = Table([[block_items]], colWidths=[PAGE_W])
            block_table.setStyle(TableStyle([
                ("BOX",  (0,0),(-1,-1), 0.4, BORDER),
                ("TOPPADDING",    (0,0),(-1,-1), 0),
                ("BOTTOMPADDING", (0,0),(-1,-1), 4),
                ("LEFTPADDING",   (0,0),(-1,-1), 0),
                ("RIGHTPADDING",  (0,0),(-1,-1), 0),
            ]))
            elements.append(KeepTogether([block_table, Spacer(1, 2*mm)]))

    elements.append(Spacer(1, 3*mm))

    # ══ 7. ASSESSMENT TABLE ════════════════════════════════════════════════════
    elements.append(_red_bar("Assessment"))
    elements.append(Spacer(1, 1*mm))

    eval_rows = data.get("evaluation", [])
    eval_headers = [
        "Competency",
        "Oral\nAssessment",
        "Written\nExam/MCQ",
        "Report/\nHomework",
        "Presen-\ntation",
        "Lab\nWork",
        "Project",
    ]
    comp_w = PAGE_W * 0.37
    other_w = (PAGE_W - comp_w) / 6

    def _x(flag) -> str:
        return "✓" if flag else ""

    eval_data_rows = []
    for ev in eval_rows:
        eval_data_rows.append([
            ev.get("competence", ""),
            _x(ev.get("oral")),
            _x(ev.get("written")),
            _x(ev.get("homework")),
            _x(ev.get("presentation")),
            _x(ev.get("tp")),
            _x(ev.get("project")),
        ])

    if not eval_data_rows:
        eval_data_rows = [["No assessment data extracted.", "", "", "", "", "", ""]]

    eval_table_obj = Table(
        [[Paragraph(h, white_sm) for h in eval_headers]] +
        [[Paragraph(str(c), center9 if i > 0 else normal)
          for i, c in enumerate(row)]
         for row in eval_data_rows],
        colWidths=[comp_w] + [other_w] * 6,
        repeatRows=1,
    )
    eval_style = [
        ("BACKGROUND",    (0,0), (-1,0),  RED),
        ("TEXTCOLOR",     (0,0), (-1,0),  WHITE),
        ("GRID",          (0,0), (-1,-1), 0.4, BORDER),
        ("VALIGN",        (0,0), (-1,-1), "MIDDLE"),
        ("ALIGN",         (1,0), (-1,-1), "CENTER"),
        ("TOPPADDING",    (0,0), (-1,-1), 3),
        ("BOTTOMPADDING", (0,0), (-1,-1), 3),
        ("LEFTPADDING",   (0,0), (-1,-1), 4),
        ("FONTSIZE",      (0,1), (-1,-1), 9),
    ]
    for ri in range(1, len(eval_data_rows) + 1):
        if ri % 2 == 0:
            eval_style.append(("BACKGROUND", (0,ri), (-1,ri), LIGHT_GREY))
    eval_table_obj.setStyle(TableStyle(eval_style))
    elements.append(eval_table_obj)
    elements.append(Spacer(1, 3*mm))

    # ══ 8. REFERENCES ══════════════════════════════════════════════════════════
    elements.append(_red_bar("Bibliographic References"))
    elements.append(Spacer(1, 1*mm))

    refs = data.get("references", [])
    if refs:
        for ref in refs:
            elements.append(Paragraph(f"• {ref}", bullet_s))
    else:
        elements.append(Paragraph(
            "No explicitly mentioned bibliographic references.", italic_sm
        ))

    # ── Build PDF ──────────────────────────────────────────────────────────────
    doc.build(elements)
    buf.seek(0)
    pdf_content = buf.read()
    
    if not pdf_content:
        raise ValueError("PDF buffer is empty after doc.build()")
    
    return pdf_content


# ═══════════════════════════════════════════════════════════════════════════════
# POINT D'ENTRÉE PUBLIC
# ═══════════════════════════════════════════════════════════════════════════════

def render_translated_fiche_pdf(raw_text: str, file_path: Optional[str] = None) -> bytes:
    """
    Pipeline complet : texte brut FR → PDF EN officiel.

    Steps:
      1. extract_fiche_data()   – parse le texte structuré
      2. translate_fiche_data() – traduit les champs textuels via LLM
      3. data_to_pdf()          – génère le PDF via reportlab

    Args:
        raw_text : texte brut extrait d'une fiche module française
        file_path : chemin du fichier d'origine

    Returns:
        bytes du PDF final en anglais
    """
    from .fiche_extractor import extract_fiche_data

    print("[template_renderer] Étape 1/4 : extraction des données structurées...")
    data = extract_fiche_data(raw_text, file_path)
    print(f"  → {len(data.get('learning_outcomes', []))} acquis, "
          f"{len(data.get('chapters', []))} séances, "
          f"{len(data.get('evaluation', []))} compétences évaluation")

    print("[template_renderer] Étape 2/4 : traduction FR → EN...")
    translated = translate_fiche_data(data)

    print("[template_renderer] Étape 3/4 : génération PDF via reportlab...")
    try:
        pdf_bytes = data_to_pdf(translated)
        print(f"  → PDF généré : {len(pdf_bytes):,} bytes")
        if not pdf_bytes:
            print("[ERROR] PDF generation returned empty bytes!")
            raise ValueError("PDF generation produced empty result")
        return pdf_bytes
    except Exception as e:
        print(f"[ERROR] PDF generation failed: {e}")
        import traceback
        traceback.print_exc()
        raise


def render_translated_fiche_html(raw_text: str, file_path: Optional[str] = None) -> str:
    """
    Même pipeline mais retourne le HTML Jinja2 rendu
    (utile pour prévisualisation dans le navigateur ou débogage).
    """
    from .fiche_extractor import extract_fiche_data

    data = extract_fiche_data(raw_text, file_path)
    translated = translate_fiche_data(data)
    return render_html(translated)
