# app/pdf_word_generator.py
"""
Générateur de PDF et DOCX pour la fiche module pédagogique.
Produit des documents conformes au design institutionnel ESPRIT :
  - Barres d'en-tête rouge (#C20000) avec texte blanc
  - Tableaux structurés avec bordures
  - Champs de métadonnées vides (l'utilisateur les remplit manuellement)
"""

import io
import re
import zipfile
from pathlib import Path
from typing import Dict, List, Optional

# ── reportlab (PDF) ───────────────────────────────────────────────────────
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.enums import TA_LEFT, TA_CENTER
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image,
)

# ── python-docx (DOCX) ───────────────────────────────────────────────────
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import nsdecls
from docx.oxml import parse_xml

# ── Parseurs internes ─────────────────────────────────────────────────────
from .output_formatter import (
    parse_chapters,
    parse_evaluation_table,
    parse_references,
    EVAL_TYPES,
)

# ═══════════════════════════════════════════════════════════════════════════
# CONSTANTES DE DESIGN
# ═══════════════════════════════════════════════════════════════════════════
ESPRIT_RED = colors.HexColor("#C20000")
ESPRIT_RED_HEX = "C20000"
ESPRIT_RED_RGB = RGBColor(0xC2, 0x00, 0x00)
WHITE = colors.white
BLACK = colors.black

# Recherche du logo ESPRIT dans les emplacements connus
LOGO_CANDIDATES = [
    Path(__file__).parent.parent / "frontend" / "esprit logo.png",
    Path(__file__).parent.parent / "frontend" / "src" / "assets" / "esprit-logo.png",
]


def _find_logo() -> Optional[str]:
    """Recherche le logo ESPRIT dans les emplacements connus."""
    for p in LOGO_CANDIDATES:
        if p.exists():
            return str(p)
    return None


def _sort_aa_key(k: str) -> int:
    """Clé de tri pour les identifiants AA (AA1, AA2, …)."""
    m = re.search(r"\d+", k)
    return int(m.group()) if m else 9999


# ═══════════════════════════════════════════════════════════════════════════
# PDF GENERATION (reportlab)
# ═══════════════════════════════════════════════════════════════════════════

def _pdf_white_bold(parent_style) -> ParagraphStyle:
    """Style pour texte blanc gras (en-têtes de tableau)."""
    return ParagraphStyle(
        '_white_bold',
        parent=parent_style,
        textColor=WHITE,
        fontName='Helvetica-Bold',
    )


def _make_red_bar(text: str, styles) -> Table:
    """Crée une barre rouge pleine largeur avec texte blanc (titre de section)."""
    style = ParagraphStyle(
        '_red_bar',
        parent=styles['Normal'],
        fontSize=12,
        fontName='Helvetica-Bold',
        textColor=WHITE,
        spaceAfter=0,
        spaceBefore=0,
        leading=16,
    )
    p = Paragraph(text, style)
    t = Table([[p]], colWidths=[170 * mm])
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), ESPRIT_RED),
        ('TEXTCOLOR', (0, 0), (-1, -1), WHITE),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('RIGHTPADDING', (0, 0), (-1, -1), 8),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
    ]))
    return t


def generate_pdf(fiche_data: Dict, language: str = "fr") -> bytes:
    """
    Génère un PDF conforme au design ESPRIT.

    Args:
        fiche_data: Dictionnaire produit par generate_complete_fiche()
        language: "fr" pour français, "en" pour anglais (défaut: "fr")

    Returns:
        Contenu binaire du fichier PDF
    """
    # Définir les labels en fonction de la langue
    labels = {
        "fr": {
            "fiche_module": "Fiche Module",
            "last_update": "Dernière mise à jour",
            "code": "Code",
            "he": "HE",
            "hne": "HNE",
            "ects": "ECTS",
            "responsable": "Responsable Module",
            "enseignants": "Enseignants – Intervenants",
            "unite_pedagogique": "Unité pédagogique",
            "unite_enseignement": "Unité d'enseignement",
            "prerequis": "Prérequis",
            "niveaux_options": "Niveaux et Options",
            "objective": "Objectif du module",
            "mode_eval": "Mode d'évaluation",
            "moyenne_text": "La moyenne de ce module est calculée comme suit :",
            "learning_outcomes": "Acquis d'apprentissage",
            "lo_text": "À la validation de ce module l'étudiant sera capable de :",
            "level": "Niveau (*)",
            "bloom_note": "* (1 : Mémoriser, 2 : Comprendre, 3 : Appliquer, 4 : Analyser, 5 : Évaluer, 6 : Créer)",
            "detailed_content": "Contenu détaillé",
            "session": "Séance",
            "chapter": "Chapitre",
            "situation": "Situation(s) d'apprentissage",
            "duration": "Durée",
            "output": "Rendu(s)",
            "no_chapters": "Aucun chapitre extrait.",
            "evaluation": "Évaluation",
            "competence": "Compétence",
            "no_eval": "Tableau d'évaluation non généré.",
            "references": "Références bibliographiques",
            "no_refs": "Aucune référence bibliographique explicitement mentionnée",
        },
        "en": {
            "fiche_module": "Module Sheet",
            "last_update": "Last update",
            "code": "Code",
            "he": "HE",
            "hne": "HNE",
            "ects": "ECTS",
            "responsable": "Module Manager",
            "enseignants": "Teachers – Instructors",
            "unite_pedagogique": "Pedagogical Unit",
            "unite_enseignement": "Teaching Unit",
            "prerequis": "Prerequisites",
            "niveaux_options": "Levels and Options",
            "objective": "Module Objective",
            "mode_eval": "Evaluation Mode",
            "moyenne_text": "The average for this module is calculated as follows:",
            "learning_outcomes": "Learning Outcomes",
            "lo_text": "Upon completion of this module, the student will be able to:",
            "level": "Level (*)",
            "bloom_note": "* (1: Remember, 2: Understand, 3: Apply, 4: Analyze, 5: Evaluate, 6: Create)",
            "detailed_content": "Detailed Content",
            "session": "Session",
            "chapter": "Chapter",
            "situation": "Learning Situation(s)",
            "duration": "Duration",
            "output": "Output(s)",
            "no_chapters": "No chapters extracted.",
            "evaluation": "Evaluation",
            "competence": "Competence",
            "no_eval": "Evaluation table not generated.",
            "references": "Bibliographic References",
            "no_refs": "No bibliographic references explicitly mentioned",
        }
    }
    lbl = labels.get(language, labels["fr"])  # Fallback sur français si langue invalide

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
    )

    styles = getSampleStyleSheet()

    # ── Styles personnalisés ──────────────────────────────────────────────
    normal = ParagraphStyle('CustomNormal', parent=styles['Normal'],
                            fontSize=10, leading=14)
    bold_style = ParagraphStyle('BoldStyle', parent=normal,
                                fontName='Helvetica-Bold')
    title_style = ParagraphStyle('ModuleTitle', parent=styles['Title'],
                                 fontSize=16, fontName='Helvetica-Bold',
                                 alignment=TA_LEFT)
    small_style = ParagraphStyle('SmallText', parent=normal,
                                 fontSize=8, leading=10,
                                 textColor=colors.grey)
    label_style = ParagraphStyle('LabelStyle', parent=normal,
                                 fontName='Helvetica-Bold',
                                 textColor=ESPRIT_RED, fontSize=10)
    white_hdr = _pdf_white_bold(normal)

    elements = []

    meta = fiche_data.get("metadata", {})
    module_name = meta.get("module_name", "Module")

    # ── 1. Logo + Titre ──────────────────────────────────────────────────
    logo_path = _find_logo()
    if logo_path:
        try:
            logo = Image(logo_path, width=40 * mm, height=15 * mm)
            elements.append(logo)
        except Exception:
            pass

    elements.append(Spacer(1, 5 * mm))
    elements.append(Paragraph(f"{lbl['fiche_module']} : {module_name}", title_style))
    elements.append(Spacer(1, 3 * mm))
    elements.append(Paragraph(f"{lbl['last_update']} : ___/___/______", normal))
    elements.append(Spacer(1, 5 * mm))

    # ── 2. Tableau Code / HE / HNE / ECTS ────────────────────────────────
    code_header = [
        Paragraph(f"<b>{lbl['code']}</b>", white_hdr),
        Paragraph(f"<b>{lbl['he']}</b>", white_hdr),
        Paragraph(f"<b>{lbl['hne']}</b>", white_hdr),
        Paragraph(f"<b>{lbl['ects']}</b>", white_hdr),
    ]
    code_values = ["", "", "", ""]  # Vide — l'utilisateur remplit

    code_table = Table([code_header, code_values], colWidths=[42.5 * mm] * 4)
    code_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), ESPRIT_RED),
        ('TEXTCOLOR', (0, 0), (-1, 0), WHITE),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('GRID', (0, 0), (-1, -1), 0.5, BLACK),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('ROWHEIGHT', (0, 1), (-1, 1), 25),
    ]))
    elements.append(code_table)
    elements.append(Spacer(1, 5 * mm))

    # ── 3. Tableau de métadonnées (valeurs vides) ─────────────────────────
    metadata_rows = [
        lbl["responsable"],
        lbl["enseignants"],
        lbl["unite_pedagogique"],
        lbl["unite_enseignement"],
        lbl["prerequis"],
        lbl["niveaux_options"],
    ]

    meta_data = []
    for label in metadata_rows:
        meta_data.append([
            Paragraph(f"<b>{label}</b>", label_style),
            Paragraph("", normal),  # Vide — l'utilisateur remplit
        ])

    meta_table = Table(meta_data, colWidths=[55 * mm, 115 * mm])
    meta_table.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), 0.5, BLACK),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('ROWHEIGHT', (0, 0), (-1, -1), 30),
    ]))
    elements.append(meta_table)
    elements.append(Spacer(1, 8 * mm))

    # ── 4. Objectif du module ─────────────────────────────────────────────
    elements.append(_make_red_bar(lbl["objective"], styles))
    elements.append(Spacer(1, 3 * mm))
    objective = fiche_data.get("objective", "")
    for line in objective.split('\n'):
        line = line.strip()
        if line.startswith('- '):
            elements.append(Paragraph(f"• {line[2:]}", normal))
        elif line:
            elements.append(Paragraph(line, normal))
    elements.append(Spacer(1, 6 * mm))

    # ── 5. Mode d'évaluation ──────────────────────────────────────────────
    elements.append(_make_red_bar(lbl["mode_eval"], styles))
    elements.append(Spacer(1, 3 * mm))
    elements.append(Paragraph(lbl["moyenne_text"], normal))
    elements.append(Spacer(1, 6 * mm))

    # ── 6. Acquis d'apprentissage ─────────────────────────────────────────
    elements.append(_make_red_bar(lbl["learning_outcomes"], styles))
    elements.append(Spacer(1, 3 * mm))
    elements.append(Paragraph(lbl["lo_text"], normal))
    elements.append(Spacer(1, 3 * mm))

    classified = fiche_data.get("classified_outcomes", {})
    if classified:
        aa_header = [
            Paragraph("<b>Code</b>", white_hdr),
            Paragraph(f"<b>{lbl['learning_outcomes']}</b>", white_hdr),
            Paragraph(f"<b>{lbl['level']}</b>", white_hdr),
        ]
        aa_rows = [aa_header]

        for aa_id in sorted(classified, key=_sort_aa_key):
            info = classified[aa_id]
            content = info.get("content", "")
            niveau = str(info.get("niveau", "")) if info.get("niveau") is not None else "—"
            aa_rows.append([
                Paragraph(aa_id, normal),
                Paragraph(content, normal),
                Paragraph(niveau, normal),
            ])

        aa_table = Table(aa_rows, colWidths=[20 * mm, 120 * mm, 30 * mm])
        aa_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), ESPRIT_RED),
            ('TEXTCOLOR', (0, 0), (-1, 0), WHITE),
            ('GRID', (0, 0), (-1, -1), 0.5, BLACK),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('ALIGN', (0, 0), (0, -1), 'CENTER'),
            ('ALIGN', (2, 0), (2, -1), 'CENTER'),
            ('LEFTPADDING', (0, 0), (-1, -1), 4),
            ('TOPPADDING', (0, 0), (-1, -1), 4),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ]))
        elements.append(aa_table)
        elements.append(Spacer(1, 2 * mm))
        elements.append(Paragraph(f"<i>{lbl['bloom_note']}</i>", small_style))

    elements.append(Spacer(1, 6 * mm))

    # ── 7. Contenu détaillé ───────────────────────────────────────────────
    elements.append(_make_red_bar(lbl["detailed_content"], styles))
    elements.append(Spacer(1, 3 * mm))

    chapters_raw = fiche_data.get("chapters_raw", "")
    chapters = parse_chapters(chapters_raw)

    if chapters:
        for i, ch in enumerate(chapters, 1):
            seance_num = str(i)
            title_raw = ch.get("title", "")
            clean_title = re.sub(r"^(?:[Cc]hapitre|[Cc]hap|[Cc]h)\s*\d*[\s:\-]*", "", title_raw).strip()
            if not clean_title:
                clean_title = title_raw.strip()

            if clean_title:
                header_text = f"{lbl['session']} {seance_num} – {lbl['chapter']} {seance_num} : {clean_title}"
            else:
                header_text = f"{lbl['session']} {seance_num} – {lbl['chapter']} {seance_num}"

            elements.append(Paragraph(f"<b>{header_text}</b>", bold_style))
            elements.append(Spacer(1, 1 * mm))

            for obj in ch.get("objectives", []):
                elements.append(Paragraph(f"&nbsp;&nbsp;• {obj}", normal))

            detail_data = [
                [Paragraph(f"<b>{lbl['situation']}</b>", label_style),
                 ch.get("situation", "")],
                [Paragraph(f"<b>{lbl['duration']}</b>", label_style),
                 ch.get("duree", "")],
                [Paragraph(f"<b>{lbl['output']}</b>", label_style),
                 ch.get("rendu", "")],
            ]
            detail_table = Table(detail_data, colWidths=[55 * mm, 115 * mm])
            detail_table.setStyle(TableStyle([
                ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('LEFTPADDING', (0, 0), (-1, -1), 4),
                ('TOPPADDING', (0, 0), (-1, -1), 3),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
            ]))
            elements.append(Spacer(1, 2 * mm))
            elements.append(detail_table)
            elements.append(Spacer(1, 4 * mm))
    else:
        elements.append(Paragraph(f"<i>{lbl['no_chapters']}</i>", normal))

    elements.append(Spacer(1, 6 * mm))

    # ── 8. Évaluation ─────────────────────────────────────────────────────
    elements.append(_make_red_bar(lbl["evaluation"], styles))
    elements.append(Spacer(1, 3 * mm))

    eval_raw = fiche_data.get("eval_raw", "")
    eval_entries = parse_evaluation_table(eval_raw)

    if eval_entries:
        eval_hdr_style = ParagraphStyle(
            '_eval_hdr', parent=normal, textColor=WHITE,
            fontName='Helvetica-Bold', fontSize=7,
        )
        eval_cell_style = ParagraphStyle(
            '_eval_cell', parent=normal, fontSize=7,
        )

        header_row = [Paragraph(f"<b>{lbl['competence']}</b>", eval_hdr_style)]
        for et in EVAL_TYPES:
            header_row.append(Paragraph(f"<b>{et}</b>", eval_hdr_style))

        eval_rows = [header_row]
        for entry in eval_entries:
            comp = entry.get("competence", "")
            evals = entry.get("evaluations", [])
            row = [Paragraph(comp, eval_cell_style)]
            for et in EVAL_TYPES:
                matched = any(
                    et.lower() in e.lower() or e.lower() in et.lower()
                    for e in evals
                )
                row.append(Paragraph("X" if matched else "", eval_cell_style))
            eval_rows.append(row)

        col_widths = [60 * mm] + [18.33 * mm] * len(EVAL_TYPES)
        eval_table = Table(eval_rows, colWidths=col_widths)
        eval_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), ESPRIT_RED),
            ('TEXTCOLOR', (0, 0), (-1, 0), WHITE),
            ('GRID', (0, 0), (-1, -1), 0.5, BLACK),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('ALIGN', (1, 0), (-1, -1), 'CENTER'),
            ('LEFTPADDING', (0, 0), (-1, -1), 3),
            ('TOPPADDING', (0, 0), (-1, -1), 3),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
        ]))
        elements.append(eval_table)
    else:
        elements.append(Paragraph(f"<i>{lbl['no_eval']}</i>", normal))

    elements.append(Spacer(1, 6 * mm))

    # ── 9. Références bibliographiques ────────────────────────────────────
    elements.append(_make_red_bar(lbl["references"], styles))
    elements.append(Spacer(1, 3 * mm))

    refs_raw = fiche_data.get("references_raw", "")
    refs = parse_references(refs_raw)

    if refs:
        ref_hdr = [Paragraph(f"<b>{lbl['references']}</b>", _pdf_white_bold(normal))]
        ref_rows = [ref_hdr]
        for ref in refs:
            ref_rows.append([Paragraph(ref, normal)])

        ref_table = Table(ref_rows, colWidths=[170 * mm])
        ref_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), ESPRIT_RED),
            ('TEXTCOLOR', (0, 0), (-1, 0), WHITE),
            ('GRID', (0, 0), (-1, -1), 0.5, BLACK),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('LEFTPADDING', (0, 0), (-1, -1), 6),
            ('TOPPADDING', (0, 0), (-1, -1), 4),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ]))
        elements.append(ref_table)
    else:
        elements.append(Paragraph(lbl["no_refs"], normal))

    # Construire le PDF
    doc.build(elements)
    return buffer.getvalue()


# ═══════════════════════════════════════════════════════════════════════════
# DOCX GENERATION (python-docx)
# ═══════════════════════════════════════════════════════════════════════════

def _set_cell_bg(cell, color_hex: str):
    """Applique une couleur de fond à une cellule DOCX."""
    shading = parse_xml(
        f'<w:shd {nsdecls("w")} w:fill="{color_hex}"/>'
    )
    cell._tc.get_or_add_tcPr().append(shading)


def _docx_add_section_header(doc: Document, text: str):
    """Ajoute une barre de section rouge pleine largeur dans le DOCX."""
    table = doc.add_table(rows=1, cols=1)
    table.style = 'Table Grid'
    cell = table.rows[0].cells[0]
    cell.text = ""
    p = cell.paragraphs[0]
    run = p.add_run(text)
    run.bold = True
    run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    run.font.size = Pt(12)
    _set_cell_bg(cell, ESPRIT_RED_HEX)


def _docx_set_header_row(table, headers: List[str], font_size: int = 10):
    """Configure la première ligne d'un tableau DOCX comme en-tête rouge."""
    for i, h in enumerate(headers):
        cell = table.rows[0].cells[i]
        cell.text = ""
        p = cell.paragraphs[0]
        run = p.add_run(h)
        run.bold = True
        run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        run.font.size = Pt(font_size)
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _set_cell_bg(cell, ESPRIT_RED_HEX)


def generate_docx(fiche_data: Dict, language: str = "fr") -> bytes:
    """
    Génère un DOCX conforme au design ESPRIT.

    Args:
        fiche_data: Dictionnaire produit par generate_complete_fiche()
        language: "fr" pour français, "en" pour anglais (défaut: "fr")

    Returns:
        Contenu binaire du fichier DOCX
    """
    # Définir les labels en fonction de la langue
    labels = {
        "fr": {
            "fiche_module": "Fiche Module",
            "last_update": "Dernière mise à jour",
            "code": "Code",
            "he": "HE",
            "hne": "HNE",
            "ects": "ECTS",
            "responsable": "Responsable Module",
            "enseignants": "Enseignants – Intervenants",
            "unite_pedagogique": "Unité pédagogique",
            "unite_enseignement": "Unité d'enseignement",
            "prerequis": "Prérequis",
            "niveaux_options": "Niveaux et Options",
            "objective": "Objectif du module",
            "mode_eval": "Mode d'évaluation",
            "moyenne_text": "La moyenne de ce module est calculée comme suit :",
            "learning_outcomes": "Acquis d'apprentissage",
            "lo_text": "À la validation de ce module l'étudiant sera capable de :",
            "level": "Niveau (*)",
            "bloom_note": "* (1 : Mémoriser, 2 : Comprendre, 3 : Appliquer, 4 : Analyser, 5 : Évaluer, 6 : Créer)",
            "detailed_content": "Contenu détaillé",
            "session": "Séance",
            "chapter": "Chapitre",
            "situation": "Situation(s) d'apprentissage",
            "duration": "Durée",
            "output": "Rendu(s)",
            "no_chapters": "Aucun chapitre extrait.",
            "evaluation": "Évaluation",
            "competence": "Compétence",
            "no_eval": "Tableau d'évaluation non généré.",
            "references": "Références bibliographiques",
            "no_refs": "Aucune référence bibliographique explicitement mentionnée",
        },
        "en": {
            "fiche_module": "Module Sheet",
            "last_update": "Last update",
            "code": "Code",
            "he": "HE",
            "hne": "HNE",
            "ects": "ECTS",
            "responsable": "Module Manager",
            "enseignants": "Teachers – Instructors",
            "unite_pedagogique": "Pedagogical Unit",
            "unite_enseignement": "Teaching Unit",
            "prerequis": "Prerequisites",
            "niveaux_options": "Levels and Options",
            "objective": "Module Objective",
            "mode_eval": "Evaluation Mode",
            "moyenne_text": "The average for this module is calculated as follows:",
            "learning_outcomes": "Learning Outcomes",
            "lo_text": "Upon completion of this module, the student will be able to:",
            "level": "Level (*)",
            "bloom_note": "* (1: Remember, 2: Understand, 3: Apply, 4: Analyze, 5: Evaluate, 6: Create)",
            "detailed_content": "Detailed Content",
            "session": "Session",
            "chapter": "Chapter",
            "situation": "Learning Situation(s)",
            "duration": "Duration",
            "output": "Output(s)",
            "no_chapters": "No chapters extracted.",
            "evaluation": "Evaluation",
            "competence": "Competence",
            "no_eval": "Evaluation table not generated.",
            "references": "Bibliographic References",
            "no_refs": "No bibliographic references explicitly mentioned",
        }
    }
    lbl = labels.get(language, labels["fr"])  # Fallback sur français si langue invalide

    doc = Document()

    # Marges de page
    for section in doc.sections:
        section.top_margin = Cm(1.5)
        section.bottom_margin = Cm(1.5)
        section.left_margin = Cm(2)
        section.right_margin = Cm(2)

    meta = fiche_data.get("metadata", {})
    module_name = meta.get("module_name", "Module")

    # ── 1. Logo ───────────────────────────────────────────────────────────
    logo_path = _find_logo()
    if logo_path:
        try:
            doc.add_picture(logo_path, width=Cm(4))
        except Exception:
            pass

    # ── 2. Titre ──────────────────────────────────────────────────────────
    title_para = doc.add_heading(f"{lbl['fiche_module']} : {module_name}", level=1)
    for run in title_para.runs:
        run.font.color.rgb = ESPRIT_RED_RGB

    doc.add_paragraph(f"{lbl['last_update']} : ___/___/______")
    doc.add_paragraph()

    # ── 3. Code / HE / HNE / ECTS ────────────────────────────────────────
    code_table = doc.add_table(rows=2, cols=4)
    code_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    code_table.style = 'Table Grid'
    _docx_set_header_row(code_table, [lbl["code"], lbl["he"], lbl["hne"], lbl["ects"]])
    # Ligne de valeurs vide
    for i in range(4):
        code_table.rows[1].cells[i].text = ""

    doc.add_paragraph()

    # ── 4. Métadonnées (vides) ────────────────────────────────────────────
    metadata_labels = [
        lbl["responsable"],
        lbl["enseignants"],
        lbl["unite_pedagogique"],
        lbl["unite_enseignement"],
        lbl["prerequis"],
        lbl["niveaux_options"],
    ]

    meta_table = doc.add_table(rows=len(metadata_labels), cols=2)
    meta_table.style = 'Table Grid'

    for i, label in enumerate(metadata_labels):
        cell_label = meta_table.rows[i].cells[0]
        cell_label.text = ""
        p = cell_label.paragraphs[0]
        run = p.add_run(label)
        run.bold = True
        run.font.color.rgb = ESPRIT_RED_RGB
        run.font.size = Pt(10)
        meta_table.rows[i].cells[1].text = ""  # Vide — l'utilisateur remplit

    # Largeur des colonnes
    for row in meta_table.rows:
        row.cells[0].width = Cm(5.5)
        row.cells[1].width = Cm(11.5)

    doc.add_paragraph()

    # ── 5. Objectif du module ─────────────────────────────────────────────
    _docx_add_section_header(doc, lbl["objective"])
    doc.add_paragraph()
    objective = fiche_data.get("objective", "")
    for line in objective.split('\n'):
        line = line.strip()
        if line.startswith('- '):
            doc.add_paragraph(line[2:], style='List Bullet')
        elif line:
            doc.add_paragraph(line)

    # ── 6. Mode d'évaluation ──────────────────────────────────────────────
    _docx_add_section_header(doc, lbl["mode_eval"])
    doc.add_paragraph()
    doc.add_paragraph(lbl["moyenne_text"])
    doc.add_paragraph()

    # ── 7. Acquis d'apprentissage ─────────────────────────────────────────
    _docx_add_section_header(doc, lbl["learning_outcomes"])
    doc.add_paragraph()
    doc.add_paragraph(lbl["lo_text"])

    classified = fiche_data.get("classified_outcomes", {})
    if classified:
        sorted_keys = sorted(classified, key=_sort_aa_key)
        aa_table = doc.add_table(rows=1 + len(sorted_keys), cols=3)
        aa_table.style = 'Table Grid'
        _docx_set_header_row(
            aa_table,
            ["Code", lbl["learning_outcomes"], lbl["level"]],
            font_size=9,
        )

        for j, aa_id in enumerate(sorted_keys, 1):
            info = classified[aa_id]
            aa_table.rows[j].cells[0].text = aa_id
            aa_table.rows[j].cells[0].paragraphs[0].alignment = \
                WD_ALIGN_PARAGRAPH.CENTER
            aa_table.rows[j].cells[1].text = info.get("content", "")
            niveau = (str(info.get("niveau", ""))
                      if info.get("niveau") is not None else "—")
            aa_table.rows[j].cells[2].text = niveau
            aa_table.rows[j].cells[2].paragraphs[0].alignment = \
                WD_ALIGN_PARAGRAPH.CENTER

        bloom_note = doc.add_paragraph(lbl["bloom_note"])
        if bloom_note.runs:
            bloom_note.runs[0].font.size = Pt(8)

    doc.add_paragraph()

    # ── 8. Contenu détaillé ───────────────────────────────────────────────
    _docx_add_section_header(doc, lbl["detailed_content"])
    doc.add_paragraph()

    chapters_raw = fiche_data.get("chapters_raw", "")
    chapters = parse_chapters(chapters_raw)

    if chapters:
        for i, ch in enumerate(chapters, 1):
            seance_num = str(i)
            title_raw = ch.get("title", "")
            clean_title = re.sub(r"^(?:[Cc]hapitre|[Cc]hap|[Cc]h)\s*\d*[\s:\-]*", "", title_raw).strip()
            if not clean_title:
                clean_title = title_raw.strip()

            if clean_title:
                header_text = f"{lbl['session']} {seance_num} – {lbl['chapter']} {seance_num} : {clean_title}"
            else:
                header_text = f"{lbl['session']} {seance_num} – {lbl['chapter']} {seance_num}"

            p = doc.add_paragraph()
            run = p.add_run(header_text)
            run.bold = True
            run.font.size = Pt(11)

            for obj in ch.get("objectives", []):
                doc.add_paragraph(obj, style='List Bullet')

            detail_table = doc.add_table(rows=3, cols=2)
            detail_table.style = 'Table Grid'

            lbl_list = [
                lbl["situation"], lbl["duration"], lbl["output"],
            ]
            values = [
                ch.get("situation", ""),
                ch.get("duree", ""),
                ch.get("rendu", ""),
            ]

            for k, (lbl_text, val) in enumerate(zip(lbl_list, values)):
                cell_l = detail_table.rows[k].cells[0]
                cell_l.text = ""
                run = cell_l.paragraphs[0].add_run(lbl_text)
                run.bold = True
                run.font.color.rgb = ESPRIT_RED_RGB
                run.font.size = Pt(9)
                cell_l.width = Cm(5.5)
                detail_table.rows[k].cells[1].text = val

            doc.add_paragraph()
    else:
        doc.add_paragraph(lbl["no_chapters"])

    # ── 9. Évaluation ─────────────────────────────────────────────────────
    _docx_add_section_header(doc, lbl["evaluation"])
    doc.add_paragraph()

    eval_raw = fiche_data.get("eval_raw", "")
    eval_entries = parse_evaluation_table(eval_raw)

    if eval_entries:
        eval_table = doc.add_table(
            rows=1 + len(eval_entries), cols=1 + len(EVAL_TYPES),
        )
        eval_table.style = 'Table Grid'
        _docx_set_header_row(
            eval_table,
            [lbl["competence"]] + EVAL_TYPES,
            font_size=7,
        )

        for j, entry in enumerate(eval_entries, 1):
            comp = entry.get("competence", "")
            evals = entry.get("evaluations", [])

            cell_comp = eval_table.rows[j].cells[0]
            cell_comp.text = comp
            if cell_comp.paragraphs[0].runs:
                cell_comp.paragraphs[0].runs[0].font.size = Pt(8)

            for k, et in enumerate(EVAL_TYPES, 1):
                matched = any(
                    et.lower() in e.lower() or e.lower() in et.lower()
                    for e in evals
                )
                cell = eval_table.rows[j].cells[k]
                cell.text = "X" if matched else ""
                cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
    else:
        doc.add_paragraph(lbl["no_eval"])

    doc.add_paragraph()

    # ── 10. Références bibliographiques ───────────────────────────────────
    _docx_add_section_header(doc, lbl["references"])
    doc.add_paragraph()

    refs_raw = fiche_data.get("references_raw", "")
    refs = parse_references(refs_raw)

    if refs:
        ref_table = doc.add_table(rows=1 + len(refs), cols=1)
        ref_table.style = 'Table Grid'

        cell = ref_table.rows[0].cells[0]
        cell.text = ""
        run = cell.paragraphs[0].add_run(lbl["references"])
        run.bold = True
        run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        _set_cell_bg(cell, ESPRIT_RED_HEX)

        for j, ref in enumerate(refs, 1):
            ref_table.rows[j].cells[0].text = ref
    else:
        doc.add_paragraph(lbl["no_refs"])

    # Sauvegarder
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ═══════════════════════════════════════════════════════════════════════════
# ZIP BUNDLE (PDF + DOCX)
# ═══════════════════════════════════════════════════════════════════════════

def generate_zip_bundle(
    fiche_data: Dict,
    base_name: str = "fiche_module",
    language: str = "fr",
) -> bytes:
    """
    Génère un ZIP contenant à la fois le PDF et le DOCX.

    Args:
        fiche_data: Dictionnaire produit par generate_complete_fiche()
        base_name:  Nom de base pour les fichiers (sans extension)
        language: "fr" pour français, "en" pour anglais (défaut: "fr")

    Returns:
        Contenu binaire du fichier ZIP
    """
    pdf_bytes = generate_pdf(fiche_data, language=language)
    docx_bytes = generate_docx(fiche_data, language=language)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{base_name}.pdf", pdf_bytes)
        zf.writestr(f"{base_name}.docx", docx_bytes)

    return buf.getvalue()
