"""
Traduction pédagogique FR → EN via LLM.
Conserve les termes techniques, la structure et le sens pédagogique.
"""

import io
import re
from pathlib import Path
from typing import List, Optional

from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Image, Table, TableStyle
from reportlab.lib import colors

from .ollama_service import ask_ollama
from .text_processor import clean_text
from .output_formatter import parse_raw_fiche_text

MAX_CHUNK_CHARS = 2_500

ESPRIT_RED = colors.HexColor("#C20000")
WHITE = colors.white
BLACK = colors.black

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


def structured_fiche_translation_prompt(fiche_json_str: str) -> str:
    """Prompt de traduction structurée pour un fiche_data JSON."""
    return f"""Tu es un traducteur expert en supports pédagogiques universitaires (fiches de module) et en terminologie technique.

Ta seule tâche est de traduire le JSON suivant du français vers l'anglais, en respectant strictement ces règles :

1. Traduire uniquement le texte français.
2. Ne jamais résumer, reformuler, ajouter ou supprimer des informations.
3. Conserver exactement le sens pédagogique et le sens technique.
4. Conserver les objectifs pédagogiques.
5. RÈGLE ABSOLUE : NE JAMAIS MODIFIER LES CLÉS DU JSON (les noms des champs doivent rester identiques).
6. Ne jamais traduire les termes techniques suivants : Hadoop, Spark, MongoDB, Docker, Kubernetes, TCP/IP, Python, Java, Hive, Neo4j, Pig, mongodump, mongorestore, MapReduce, HDFS, ECTS, etc.
7. Conserver entièrement la structure du JSON initiale : dictionnaires, listes, tableaux, sous-éléments et ordre des éléments.
8. Ne jamais ajouter de commentaires, de notes ou de texte avant/après le JSON.
9. Réponds UNIQUEMENT avec le JSON traduit, rien d'autre (pas de ```json, pas de préambule).

JSON à traduire :
-----------------------
{fiche_json_str}
-----------------------

JSON traduit :"""


def course_translation_prompt(text: str) -> str:
    """Prompt de traduction pédagogique avec règles strictes."""
    return f"""Tu es un traducteur expert en supports de cours universitaires et en terminologie technique.

Traduis le texte suivant du français vers l'anglais.

Règles impératives :
- Traduire uniquement le texte français.
- Ne jamais résumer, reformuler, ajouter ou supprimer des informations.
- Ne pas résumer.
- Conserver exactement le sens pédagogique et le sens technique.
- Conserver les objectifs pédagogiques.
- Conserver les termes techniques.
- Ne jamais traduire les noms des technologies, frameworks, langages, protocoles ou outils (ex: Hadoop, Spark, MongoDB, Docker, Kubernetes, TCP/IP, Python, Java, Hive, Neo4j, etc.).
- Garder la structure du document original : titres, sections, listes, tableaux, paragraphes, puces, indentation et mise en forme Markdown.
- Conserver les listes à puces et les tableaux.
- Ne pas ajouter d'explication, de commentaire, de note ou de préambule.
- IMPORTANT : Tu DOIS formater ta réponse en **Markdown**.
- Utilise des titres Markdown (ex: `## Titre`) pour les sections principales.
- Convertis les données structurées (comme le Code/ECTS ou les tableaux d'acquis) en véritables **tableaux Markdown** (ex: `| Col 1 | Col 2 |`).
- Répondre UNIQUEMENT avec la traduction formatée en Markdown, sans aucun texte avant ou après.

Texte à traduire :
-----------------------
{text}
-----------------------

Traduction Markdown :"""


def _append_within_limit(parts: List[str], current: str, piece: str, max_chars: int) -> str:
    """Ajoute un fragment au bloc courant ou démarre un nouveau bloc."""
    if not piece:
        return current
    candidate = piece if not current else f"{current}{piece}"
    if len(candidate) <= max_chars:
        return candidate
    if current.strip():
        parts.append(current)
    if len(piece) <= max_chars:
        return piece
    words = piece.split(" ")
    buffer = ""
    for word in words:
        next_buffer = word if not buffer else f"{buffer} {word}"
        if len(next_buffer) <= max_chars:
            buffer = next_buffer
        else:
            if buffer.strip():
                parts.append(buffer)
            buffer = word
    return buffer


def _split_into_chunks(text: str, max_chars: int = MAX_CHUNK_CHARS) -> List[str]:
    """Découpe le texte en blocs en respectant les paragraphes."""
    if len(text) <= max_chars:
        return [text]

    paragraphs = re.split(r"\n\n+", text)
    chunks: List[str] = []
    current = ""

    for paragraph in paragraphs:
        block = paragraph if not current else f"{current}\n\n{paragraph}"
        if len(block) <= max_chars:
            current = block
            continue

        if current.strip():
            chunks.append(current)
            current = ""

        for line in paragraph.split("\n"):
            current = _append_within_limit(chunks, current, line, max_chars)
            if current and len(current) >= max_chars:
                chunks.append(current)
                current = ""
            elif current:
                current += "\n"

        current = current.rstrip("\n")

    if current.strip():
        chunks.append(current.strip())

    return chunks or [text]


def _clean_json_response(raw: str) -> str:
    """Nettoie la réponse JSON du LLM (supprime ```json, ```, préambules, etc.)."""
    cleaned = raw.strip()
    prefixes = (
        "JSON traduit :",
        "JSON traduit:",
        "Traduction JSON :",
        "Traduction JSON:",
        "Here is the translated JSON:",
        "Here is the translated JSON :",
    )
    for prefix in prefixes:
        if cleaned.lower().startswith(prefix.lower()):
            cleaned = cleaned[len(prefix):].strip()
            break
    # Supprime les blocs markdown ```json et ```
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"\s*```$", "", cleaned, flags=re.MULTILINE)
    return cleaned.strip()


def _clean_translation(raw: str) -> str:
    """Retire d'éventuels préambules ajoutés par le LLM."""
    cleaned = raw.strip()
    prefixes = (
        "Traduction :",
        "Traduction:",
        "Translation :",
        "Translation:",
        "Here is the translation:",
        "Here is the translation :",
    )
    lowered = cleaned.lower()
    for prefix in prefixes:
        if lowered.startswith(prefix.lower()):
            cleaned = cleaned[len(prefix):].strip()
            break
    return cleaned


import json


def _translate_structure_preserving_keys(value):
    """Traduit récursivement les valeurs textuelles d'une structure JSON sans changer la structure."""
    if isinstance(value, dict):
        return {key: _translate_structure_preserving_keys(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_translate_structure_preserving_keys(item) for item in value]
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return value
        return _clean_translation(ask_ollama(course_translation_prompt(stripped)))
    return value


def translate_structured_fiche(fiche_data: dict) -> dict:
    """Traduit un dictionnaire fiche_data en utilisant la traduction structurée JSON."""
    fiche_json_str = json.dumps(fiche_data, ensure_ascii=False)
    prompt = structured_fiche_translation_prompt(fiche_json_str)
    raw_response = ask_ollama(prompt)
    cleaned_json = _clean_json_response(raw_response)
    try:
        translated = json.loads(cleaned_json)
        return translated
    except Exception as e:
        print(f"[WARN] Structured JSON translation failed: {e}, falling back to per-field translation...")
        return _translate_structure_preserving_keys(fiche_data)


def _looks_like_fiche_module(text: str) -> bool:
    """Vérifie si le texte semble être une fiche module ESPRIT."""
    text_lower = text.lower()

    if "fiche module" in text_lower or "module sheet" in text_lower:
        return True

    strong_markers = [
        "objectif du module",
        "module objective",
        "acquis d'apprentissage",
        "learning outcomes",
        "mode d'évaluation",
        "evaluation mode",
        "contenu détaillé",
        "detailed content",
        "bibliographic references",
        "références bibliographiques",
    ]
    if sum(1 for marker in strong_markers if marker in text_lower) >= 2:
        return True

    return "last update" in text_lower and ("code" in text_lower or "ects" in text_lower or "prerequisites" in text_lower)


def translate_text(text: str) -> dict | str:
    """
    Traduit un support de cours FR → EN.
    Si le texte est une fiche module, retourne un fiche_data structuré.
    Sinon retourne une chaîne Markdown.
    """
    text = clean_text(text)
    if not text.strip():
        return ""

    if _looks_like_fiche_module(text):
        print("[INFO] Detected fiche module, using structured translation...")
        fiche_data = parse_raw_fiche_text(text)
        return translate_structured_fiche(fiche_data)

    # Fallback: traduction brute en chunks pour supports classiques
    chunks = _split_into_chunks(text)
    translated_parts: List[str] = []

    for index, chunk in enumerate(chunks, start=1):
        if len(chunks) > 1:
            print(
                f"[INFO] Traduction du segment {index}/{len(chunks)} "
                f"({len(chunk):,} caractères)..."
            )
        prompt = course_translation_prompt(chunk)
        result = _clean_translation(ask_ollama(prompt))
        translated_parts.append(result)

    if len(translated_parts) == 1:
        return translated_parts[0]
    return "\n\n".join(translated_parts)


def translate_file(file_path: str) -> dict | str:
    """Extrait et traduit un fichier de support de cours."""
    from .document_reader import extract_text

    raw = extract_text(str(Path(file_path)))
    return translate_text(raw)


def _escape_pdf_text(text: str) -> str:
    """Échappe le texte pour les paragraphes ReportLab."""
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def translate_fiche_data(fiche_data: dict) -> dict:
    """
    Traduit les champs d'un fiche_data (dictionnaire retourné par generate_complete_fiche)
    en anglais, en conservant la structure, en utilisant la traduction structurée JSON.
    """
    return translate_structured_fiche(fiche_data)


def _pdf_white_bold(parent_style):
    """Style pour texte blanc gras (en-têtes de tableau)."""
    return ParagraphStyle(
        '_white_bold',
        parent=parent_style,
        textColor=WHITE,
        fontName='Helvetica-Bold',
    )


def _sort_aa_key(k: str) -> int:
    """Clé de tri pour les identifiants AA (AA1, AA2, …)."""
    m = re.search(r"\d+", k)
    return int(m.group()) if m else 9999


def parse_translated_text_to_dict(text: str, title: str) -> dict:
    lines = text.strip().split("\n")
    i = 0
    parsed = {
        "metadata": {
            "module_name": title,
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

    while i < len(lines) and not lines[i].strip():
        i += 1
    if i < len(lines):
        if lines[i].startswith("#"):
            parsed["metadata"]["module_name"] = lines[i].lstrip("#").strip()
            i += 1
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i < len(lines):
        if any(k in lines[i].lower() for k in ["last update", "dernière mise à jour"]):
            parsed["metadata"]["last_update"] = lines[i]
            i += 1

    current_section = "objective"
    section_lines = {
        "objective": [],
        "chapters": [],
        "evaluation": [],
        "references": [],
        "outcomes": [],
        "mode_eval": []
    }

    for line in lines[i:]:
        line_lower = line.strip().lower()
        clean_lower = line_lower.lstrip("#* ").strip()
        
        if clean_lower in ["detailed content", "contenu détaillé"]:
            current_section = "chapters"
            continue
        elif clean_lower in ["evaluation", "évaluation"] or "evaluation table" in clean_lower or "tableau d'évaluation" in clean_lower:
            current_section = "evaluation"
            continue
        elif clean_lower in ["bibliographic references", "références bibliographiques", "references", "références"]:
            current_section = "references"
            continue
        elif clean_lower in ["evaluation mode", "mode d'évaluation"]:
            current_section = "mode_eval"
            continue
        elif clean_lower in ["learning outcomes", "acquis d'apprentissage"]:
            current_section = "outcomes"
            continue
        elif clean_lower in ["module objective", "objectif du module"]:
            current_section = "objective"
            continue
            
        section_lines[current_section].append(line)

    parsed["objective"] = "\n".join(section_lines["objective"]).strip()
    parsed["chapters_raw"] = "\n".join(section_lines["chapters"]).strip()
    parsed["eval_raw"] = "\n".join(section_lines["evaluation"]).strip()
    parsed["references_raw"] = "\n".join(section_lines["references"]).strip()
    
    classified_outcomes = {}
    outcomes_text = "\n".join(section_lines["outcomes"]).strip()
    if outcomes_text:
        outcomes_lines = outcomes_text.split("\n")
        if any(l.strip().startswith('|') for l in outcomes_lines):
            header_skipped = False
            for l in outcomes_lines:
                l_s = l.strip()
                if not l_s.startswith('|'): continue
                parts = [p.strip() for p in l_s.split('|')[1:-1]]
                if not parts: continue
                if all(re.match(r"^[\-\s:]+$", p) for p in parts): continue
                if not header_skipped:
                    header_skipped = True
                    continue
                
                aa_id = parts[0]
                content = parts[1] if len(parts) > 1 else ""
                niveau = parts[2] if len(parts) > 2 else ""
                classified_outcomes[aa_id] = {
                    "content": content,
                    "niveau": niveau
                }
    parsed["classified_outcomes"] = classified_outcomes

    return parsed

def generate_translation_pdf(input: str | dict, title: str = "Translated Course Material") -> bytes:
    """Génère un PDF à partir d'un texte traduit OU d'un fiche_data structuré."""
    from .pdf_word_generator import generate_pdf
    if isinstance(input, dict):
        return generate_pdf(input, language="en")
    parsed = parse_translated_text_to_dict(input, title)
    return generate_pdf(parsed, language="en")


def generate_translation_zip(input: str | dict, title: str = "Translated Course Material") -> bytes:
    """Génère un ZIP contenant le PDF et le DOCX à partir d'un texte OU d'un fiche_data."""
    from .pdf_word_generator import generate_zip_bundle
    if isinstance(input, dict):
        base_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", input.get("metadata", {}).get("module_name", title)).strip("_").lower()
        if not base_name:
            base_name = "fiche_module"
        return generate_zip_bundle(input, base_name=base_name, language="en")
    parsed = parse_translated_text_to_dict(input, title)
    base_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", title).strip("_").lower()
    if not base_name:
        base_name = "fiche_module"
    return generate_zip_bundle(parsed, base_name=base_name, language="en")
