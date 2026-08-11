"""
fiche_auditor.py
================
Module d'évaluation et d'audit automatique d'une ancienne fiche module (Module 1).
Analyse les fiches pédagogiques (PDF, DOCX, TXT, MD) pour détecter :
- Problèmes de structure et complétude
- Défauts dans les acquis d'apprentissage (AA)
- Incohérences avec la taxonomie de Bloom
- Ruptures de cohérence pédagogique (objectifs -> contenu -> évaluation)
- Défauts de qualité linguistique (troncatures, anglicismes, répétitions)

Génère un rapport JSON complet avec scores par catégorie /100, score global,
liste d'erreurs qualifiées (LOW, MEDIUM, HIGH) et recommandations ciblées.
"""

import re
import json
import logging
from pathlib import Path
from typing import Dict, List, Any, Tuple, Optional, Set

from app.bloom_classifier import classify_learning_outcomes, BLOOM_DATA, _normalize_text
from app.document_reader import extract_text
from app.bloom_utils import (
    parse_aa_units,
    evaluate_bloom_coherence,
    extract_action_verbs,
    parse_declared_levels as _parse_declared_levels_util,
    is_aa_truncated,
    BLOOM_GLOSSARY,
    AMBIGUOUS_VERBS_MAPPING,
    VAGUE_VERBS_MAPPING,
)

logger = logging.getLogger(__name__)

BLOOM_VERBS_FILE = Path(__file__).resolve().parent.parent / "bloom_verbs.json"




KNOWN_PUBLISHERS = [
    "dunod", "eyrolles", "o'reilly", "oreilly", "springer", "pearson", "wiley",
    "prentice", "gallimard", "puf", "presses", "fayard", "seuil", "macmillan",
    "addison-wesley", "dalloz", "editions", "éditions", "nathan", "hachette",
    "armand colin", "ellipse", "ellipses", "vuibert", "lavoisier", "manning",
    "packt", "cambridge", "oxford", "mit press", "ieee", "acm"
]

ENGLISH_MARKERS = [
    (r"\bthe\b", "the"), (r"\band\b", "and"), (r"\bwith\b", "with"),
    (r"\bfor\b", "for"), (r"\bhow to\b", "how to"),
    (r"\bintroduction to\b", "introduction to"), (r"\bkey features\b", "key features"),
    (r"\boverview\b", "overview"), (r"\bcourse summary\b", "course summary")
]

TRUNCATION_PATTERNS = [
    r"\bà\.$", r"\bde\.$", r"\bde la\.$", r"\bdu\.$", r"\bles\.$", r"\bla\.$",
    r"\ble\.$", r"\bdes\.$", r"\bun\.$", r"\bune\.$", r"\bet\.$", r"\bau\.$",
    r"\bqui\.$", r"\bpour\.$", r"\bavec\.$", r"\bque\.$", r"\bd['’]\.$"
]

PLACEHOLDERS = [
    "tbd", "to be defined", "à compléter", "à préciser", "non spécifiée",
    "non specifiee", "inconnu", "lorem ipsum", "xxx", "n/a", "aucune référence",
    "pas de référence", "aucune bibliographie"
]

# ---------------------------------------------------------------------------
# Marqueurs délimitant la véritable table "Acquis d'apprentissage" (AA), pour
# empêcher le parsing de capturer des réutilisations ultérieures des labels
# AA1, AA2... dans d'autres sections du document (tableau "Evaluation",
# "Matrice de compétences", etc.), qui produisaient des faux positifs de
# troncature et de doublons ("X X X X X X").
# ---------------------------------------------------------------------------
_AA_SECTION_END_MARKERS = [
    r"Contenu\s+détaillé",
    r"Programme\s+détaillé",
    r"\*\s*:\s*\(\s*1\s*:\s*Mémoriser",     # légende classique des niveaux Bloom
    r"\(\s*1\s*:\s*Mémoriser",              # légende variante (sans '*' devant)
    r"Evaluation\s*:\s*\n?\s*Oral",         # tableau des modalités d'évaluation
    r"Matrice\s+de\s+compétences",
    r"Objectifs?\s+du\s+développement\s+durable",
    r"Chapitre\s*1\b",
    r"Chapitre1\b",
    r"Prosit\s*1\b",
    r"Prosit1\b",
]


def _isolate_aa_section(text: str) -> str:
    """
    Isole strictement le texte correspondant à la table d'origine des acquis
    d'apprentissage (AA), pour éviter que le parsing de AA1, AA2... ne capture
    par erreur une réutilisation ultérieure de ces mêmes labels ailleurs dans
    le document (ex: tableau "Evaluation" avec des colonnes X, "Matrice de
    compétences" avec des colonnes X, etc.).

    Stratégie :
      1. Trouver le point de départ : la véritable table AA, identifiée par
         l'en-tête "Acquis d'apprentissage" suivi de près par le mot "Niveau"
         (ce qui la distingue d'une simple mention narrative du terme).
      2. Trouver le point de fin : le premier marqueur de fin de table
         rencontré après ce point de départ (légende Bloom, "Contenu détaillé",
         "Evaluation", "Matrice de compétences", premier chapitre/Prosit...).
      3. Retourner uniquement le texte compris entre ces deux bornes.

    Si aucun en-tête de table n'est trouvé, retourne le texte complet
    (comportement de repli identique à avant cette correction) pour ne pas
    casser l'extraction sur des formats de fiche non encore rencontrés.
    """
    if not text:
        return text

    # 1. Point de départ : en-tête de la véritable table des AA
    start_idx = None
    for m in re.finditer(r"Acquis\s+d['’]apprentissage", text, re.IGNORECASE):
        window = text[m.end(): m.end() + 400]
        if re.search(r"Niveau", window, re.IGNORECASE):
            start_idx = m.start()
            break

    if start_idx is None:
        # Repli : démarrer directement au premier "AA1" trouvé, s'il existe.
        first_aa = re.search(r"\bAA\s*1\b", text)
        start_idx = first_aa.start() if first_aa else 0

    # 2. Point de fin : premier marqueur de fin de table après le départ
    search_zone = text[start_idx:]
    end_offset = len(search_zone)
    for pattern in _AA_SECTION_END_MARKERS:
        m = re.search(pattern, search_zone, re.IGNORECASE)
        if m and m.start() < end_offset:
            end_offset = m.start()

    isolated = search_zone[:end_offset]

    # Garde-fou : si l'isolation produit un texte anormalement court (par ex.
    # un marqueur de fin trouvé immédiatement après le départ, signe probable
    # d'un faux positif de marqueur), on revient prudemment au texte complet
    # plutôt que de risquer de perdre les vrais AA.
    if len(isolated.strip()) < 30:
        return text

    return isolated


def _load_bloom_glossary() -> Dict[str, Dict[str, Any]]:
    """Charge le glossaire Bloom avec mapping verbe -> niveau (1 à 6)."""
    glossary = {}
    
    # 1. Charger verbes généraux / vagues par défaut
    for verb, info in VAGUE_VERBS_MAPPING.items():
        glossary[_normalize_text(verb)] = info

    # 2. Charger bloom_verbs.json si présent
    if BLOOM_VERBS_FILE.exists():
        try:
            with BLOOM_VERBS_FILE.open("r", encoding="utf-8") as f:
                raw_data = json.load(f)
                for lvl_str, data in raw_data.items():
                    lvl_int = int(lvl_str)
                    lvl_name = data.get("niveau", f"Niveau {lvl_int}")
                    for verb in data.get("verbes", []):
                        norm_v = _normalize_text(verb)
                        glossary[norm_v] = {
                            "level": lvl_int,
                            "level_name": lvl_name,
                            "is_vague": False
                        }
        except Exception as e:
            logger.warning(f"Erreur chargement bloom_verbs.json: {e}")

    return glossary


BLOOM_GLOSSARY = _load_bloom_glossary()


def _extract_pptx_text(path: Path) -> str:
    """
    Extraction de secours pour les fichiers PowerPoint (.pptx/.ppt), utilisée
    si document_reader.extract_text() ne gère pas déjà ce format ou échoue.

    Contrairement au bug précédent (où .pptx n'était pas dans la liste des
    extensions reconnues par extract_content, ce qui faisait retourner le
    CHEMIN du fichier au lieu de son contenu, produisant ~100-130 caractères
    de "texte" correspondant en réalité au chemin Windows lui-même), cette
    fonction parcourt explicitement TOUTES les diapositives de la
    présentation et TOUTES leurs zones de texte (titre, corps, zones de texte
    additionnelles, cellules de tableaux), plus les notes de diapositive si
    présentes.
    """
    try:
        from pptx import Presentation
    except ImportError:
        logger.warning(
            "python-pptx n'est pas installé : impossible d'extraire le contenu "
            "du fichier PowerPoint '%s'.", path
        )
        return ""

    try:
        prs = Presentation(str(path))
    except Exception as e:
        logger.warning("Échec d'ouverture du fichier PowerPoint '%s' : %s", path, e)
        return ""

    parts: List[str] = []
    try:
        for slide in prs.slides:
            for shape in slide.shapes:
                if getattr(shape, "has_text_frame", False):
                    for paragraph in shape.text_frame.paragraphs:
                        line = "".join(run.text for run in paragraph.runs)
                        if line.strip():
                            parts.append(line)
                if getattr(shape, "has_table", False):
                    for row in shape.table.rows:
                        for cell in row.cells:
                            if cell.text and cell.text.strip():
                                parts.append(cell.text)
            if getattr(slide, "has_notes_slide", False) and slide.notes_slide is not None:
                notes_tf = slide.notes_slide.notes_text_frame
                if notes_tf and notes_tf.text.strip():
                    parts.append(notes_tf.text)
    except Exception as e:
        logger.warning("Erreur pendant le parcours des diapositives de '%s' : %s", path, e)

    return "\n".join(parts)


def extract_content(file_path_or_text: str) -> str:
    """Extrait le texte brut si un chemin de fichier est passé, sinon retourne le texte."""
    path = Path(file_path_or_text)
    if path.exists() and path.is_file():
        suffix = path.suffix.lower()

        if suffix in [".pdf", ".docx", ".doc", ".txt", ".md"]:
            try:
                text = extract_text(str(path))
                if text and text.strip():
                    return text
            except Exception as e:
                logger.warning("Échec extraction via document_reader pour '%s' : %s", path, e)
            return path.read_text(encoding="utf-8", errors="ignore")

        if suffix in [".pptx", ".ppt"]:
            # 1. Essayer d'abord document_reader.extract_text, au cas où il
            #    gérerait déjà ce format.
            try:
                text = extract_text(str(path))
                if text and len(text.strip()) > 50:
                    return text
            except Exception as e:
                logger.warning(
                    "document_reader.extract_text a échoué pour le PowerPoint "
                    "'%s' : %s. Repli sur l'extraction directe via python-pptx.",
                    path, e
                )
            # 2. Repli : extraction directe via python-pptx sur toutes les
            #    diapositives (voir _extract_pptx_text).
            text = _extract_pptx_text(path)
            if text.strip():
                return text
            logger.warning(
                "Extraction .pptx vide pour '%s' malgré les deux méthodes tentées. "
                "Le fichier est peut-être corrompu, protégé, ou sans contenu textuel "
                "(diapositives entièrement composées d'images).", path
            )
            return ""

    return file_path_or_text


def _extract_action_verb(aa_text: str) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """Extrait le verbe d'action initial (rétrocompatibilité)."""
    verbs = extract_action_verbs(aa_text)
    if verbs:
        return verbs[0]
    return None, None, None


def _parse_declared_levels(level_val: Any, body: str = "") -> List[int]:
    """Extrait les niveaux déclarés (délégué à bloom_utils)."""
    return _parse_declared_levels_util(level_val, body)


def parse_aa_items(text: str) -> List[Dict[str, Any]]:
    """
    Extrait les acquis d'apprentissage du document sous forme d'unités
    indépendantes (AA simples, sous-lignes).

    Isole d'abord strictement la table d'origine des AA (voir
    _isolate_aa_section) avant de la transmettre à parse_aa_units, pour
    empêcher toute capture d'une réutilisation ultérieure des labels AAx
    ailleurs dans le document (tableau Evaluation, Matrice de compétences...).
    """
    aa_section_text = _isolate_aa_section(text)
    return parse_aa_units(aa_section_text)



def check_title(text: str) -> bool:
    """Détecte la présence d'un titre ou intitulé de module valide sous plusieurs formats."""
    if re.search(r"^#+\s+[^\n]+", text, re.M):
        return True
    
    title_pattern = (
        r"(?:Fiche\s+Module|Intitulé\s+(?:du\s+module|du\s+cours|officiel)|"
        r"Nom\s+du\s+module|Module\s*[:\-–]|Intitulé\s*[:\-–]|"
        r"Cours\s*[:\-–]|Titre\s*[:\-–]|Matière\s*[:\-–]|"
        r"Code\s+Module|Fiche\s+de\s+module)"
    )
    if re.search(title_pattern, text, re.I):
        return True
        
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    for line in lines[:10]:
        if re.search(r"\b(?:Module|Cours|Fiche|Matière)\b", line, re.I):
            return True
        if 5 < len(line) < 80 and line.isupper():
            return True
            
    return False


def audit_references(text: str) -> Tuple[bool, bool, bool, str]:
    """
    Analyse flexible des références bibliographiques.
    Returns: (has_section, has_valid_refs, is_incomplete, status_description)
    """
    lower_text = text.lower()
    
    ref_match = re.search(
        r"(?:références|references|bibliographie|ouvrages|lectures\s+recommandées|sources)\b",
        text, re.I
    )
    has_ref_section = bool(ref_match)
    
    no_ref_disclaimer = bool(re.search(
        r"(?:aucune\s+référence|pas\s+de\s+référence|no\s+references?|non\s+mentionnée|à\s+compléter|tbd|n/a)\b",
        lower_text
    ))
    
    if no_ref_disclaimer:
        return has_ref_section, False, False, "Absence explicite de références bibliographiques."
        
    ref_sec_content = ""
    if ref_match:
        after_match = text[ref_match.start():]
        ref_sec_content = after_match[:1500]
    else:
        ref_sec_content = text
        
    ref_sec_lower = ref_sec_content.lower()
    
    has_date_url_isbn = bool(re.search(r"\(\d{4}\)|\b\d{4}\b|https?://|www\.|isbn\s*[\d\-]+|doi\s*:\s*10\.", ref_sec_content, re.I))
    has_publisher = any(pub in ref_sec_lower for pub in KNOWN_PUBLISHERS)
    has_citation_style = bool(re.search(r"[A-Z][a-z]+,\s*[A-Z]\.|\".+?\"|«.+?»|\bvol\.\s*\d+|\bpp\.\s*\d+", ref_sec_content))
    
    ref_lines = [l.strip() for l in ref_sec_content.splitlines() if len(l.strip()) > 15]
    has_book_list = has_ref_section and len(ref_lines) > 1
    
    if has_date_url_isbn or (has_publisher and has_citation_style):
        return True, True, False, "Références bibliographiques valides et complètes."
        
    if has_publisher or has_citation_style or has_book_list:
        return True, True, True, "Références bibliographiques présentes mais partiellement incomplètes (éditeur ou auteur identifié, sans date/URL/ISBN)."
        
    if has_ref_section and len(ref_lines) > 0:
        return True, True, True, "Section références présente mais sommaire."
        
    return False, False, False, "Aucune référence bibliographique trouvée."


def audit_fiche(content_or_path: str) -> Dict[str, Any]:
    """
    Effectue l'audit complet d'une fiche module.
    Retourne le rapport de diagnostic JSON structuré.
    """
    text = extract_content(content_or_path)
    lower_text = text.lower()
    
    errors: List[Dict[str, Any]] = []
    recommendations: List[str] = []
    
    # ---------------------------------------------------------
    # A. Audit Structure & Complétude
    # ---------------------------------------------------------
    structure_score = 100.0
    completeness_score = 100.0
    
    has_title = check_title(text)
    has_objectives = bool(re.search(r"objectif|acquis|compétence", text, re.I))
    has_chapters = bool(re.search(r"chapitre|séance|programme|déroulement|contenu", text, re.I))
    has_eval = bool(re.search(r"évaluation|evaluation|examen|contrôle|modalités", text, re.I))
    
    has_ref_sec, has_valid_refs, is_ref_incomplete, ref_status = audit_references(text)
    
    if not has_title:
        structure_score -= 15.0
        errors.append({
            "category": "Structure",
            "severity": "HIGH",
            "location": "En-tête",
            "problem": "Le titre ou l'intitulé officiel du module est absent ou non identifié.",
            "recommendation": "Ajouter un titre clair au début de la fiche module."
        })
    if not has_objectives:
        structure_score -= 25.0
        errors.append({
            "category": "Structure",
            "severity": "HIGH",
            "location": "Section Objectifs",
            "problem": "La section des objectifs pédagogiques et acquis d'apprentissage est manquante.",
            "recommendation": "Ajouter une section dédiée aux objectifs et acquis d'apprentissage (AA)."
        })
    if not has_chapters:
        structure_score -= 20.0
        errors.append({
            "category": "Structure",
            "severity": "HIGH",
            "location": "Section Programme",
            "problem": "Le contenu pédagogique et le découpage en chapitres/séances sont absents.",
            "recommendation": "Détailler le programme cours/séances avec les chapitres."
        })
    if not has_eval:
        structure_score -= 20.0
        errors.append({
            "category": "Structure",
            "severity": "HIGH",
            "location": "Section Évaluation",
            "problem": "Les modalités d'évaluation ne sont pas spécifiées.",
            "recommendation": "Définir explicitement les modalités et critères d'évaluation."
        })
    if not has_valid_refs:
        structure_score -= 15.0
        errors.append({
            "category": "Structure",
            "severity": "MEDIUM",
            "location": "Section Références",
            "problem": f"Absence de références bibliographiques ({ref_status}).",
            "recommendation": "Ajouter des références bibliographiques valides (ouvrages, articles, éditeurs)."
        })
    elif is_ref_incomplete:
        structure_score -= 5.0
        errors.append({
            "category": "Structure",
            "severity": "LOW",
            "location": "Section Références",
            "problem": f"Références incomplètes : {ref_status}",
            "recommendation": "Enrichir les références bibliographiques en précisant l'année d'édition, l'Éditeur ou le numéro ISBN."
        })

    # Détection de placeholders
    placeholder_count = 0
    for ph in PLACEHOLDERS:
        if ph in lower_text:
            placeholder_count += 1
            completeness_score -= 8.0
            errors.append({
                "category": "Structure",
                "severity": "MEDIUM",
                "location": "Document",
                "problem": f"Présence de la mention générique/placeholder '{ph}'.",
                "recommendation": f"Remplacer les mentions incomplètes '{ph}' par des informations définitives."
            })
            
    word_count = len(re.findall(r"\b\w+\b", text))
    if word_count < 80:
        completeness_score -= 30.0
        errors.append({
            "category": "Complétude",
            "severity": "HIGH",
            "location": "Global",
            "problem": f"Le document est très court ({word_count} mots).",
            "recommendation": "Enrichir le contenu de la fiche pour couvrir toutes les sections pédagogiques."
        })
    elif word_count < 180:
        completeness_score -= 15.0
        errors.append({
            "category": "Complétude",
            "severity": "MEDIUM",
            "location": "Global",
            "problem": f"Le document pourrait être plus détaillé ({word_count} mots).",
            "recommendation": "Détailler davantage les parties du cours et des travaux pratiques."
        })
        
    structure_score = max(0.0, min(100.0, structure_score))
    completeness_score = max(0.0, min(100.0, completeness_score))

    # ---------------------------------------------------------
    # B. Audit Acquis d'Apprentissage (AA)
    # ---------------------------------------------------------
    aa_items = parse_aa_items(text)
    aa_score = 100.0
    
    if not aa_items:
        aa_score = 40.0
        errors.append({
            "category": "Acquis d'apprentissage",
            "severity": "HIGH",
            "location": "Section AA",
            "problem": "Impossible d'extraire des acquis d'apprentissage structurés (AA1, AA2...).",
            "recommendation": "Structurer les acquis d'apprentissage sous forme de liste numérotée (AA1, AA2...)."
        })
    else:
        seen_texts = set()
        for item in aa_items:
            aa_id = item["id"]
            aa_text = item["text"]
            
            # Troncature (utilisant l'heuristique affinée is_aa_truncated)
            if is_aa_truncated(aa_text):
                aa_score -= 15.0
                errors.append({
                    "category": "Acquis d'apprentissage",
                    "severity": "HIGH",
                    "location": aa_id,
                    "problem": f"L'acquis d'apprentissage {aa_id} est tronqué ou incomplet ('{aa_text[-30:]}').",
                    "recommendation": f"Compléter la phrase de l'objectif {aa_id}."
                })

            # Recommandation facultative pour verbe général d'attitude (sans pénalité de score ni erreur)
            raw_v, norm_core, norm_full = _extract_action_verb(aa_text)
            if norm_core:
                bloom_info = BLOOM_GLOSSARY.get(norm_core) or BLOOM_GLOSSARY.get(norm_full)
                if bloom_info and bloom_info.get("is_vague"):
                    rec_msg = f"Pour {aa_id}, le verbe général '{raw_v}' est compréhensible. Il est facultativement suggéré d'utiliser un verbe d'action directement observable (ex: expliquer, calculer, concevoir) pour faciliter l'évaluation."
                    if rec_msg not in recommendations:
                        recommendations.append(rec_msg)

            # Doublons
            norm_body = _normalize_text(aa_text)
            if norm_body in seen_texts:
                aa_score -= 10.0
                errors.append({
                    "category": "Acquis d'apprentissage",
                    "severity": "MEDIUM",
                    "location": aa_id,
                    "problem": f"L'objectif {aa_id} est un doublon d'un autre acquis d'apprentissage.",
                    "recommendation": f"Supprimer ou reformuler l'objectif {aa_id} pour apporter une compétence distincte."
                })
            else:
                seen_texts.add(norm_body)

    aa_score = max(0.0, min(100.0, aa_score))

    # ---------------------------------------------------------
    # C. Audit Taxonomie de Bloom (Gestion robuste multi-verbes sans faux positifs)
    # ---------------------------------------------------------
    bloom_score = 100.0
    bloom_levels_found = set()
    
    if aa_items:
        for item in aa_items:
            aa_id = item.get("sub_id") or item.get("id", "AA")
            res = evaluate_bloom_coherence(item)
            
            status = res.get("status")
            severity = res.get("severity")
            details = res.get("details", "")
            
            for va in res.get("verbs_analysis", []):
                if va.get("level"):
                    bloom_levels_found.add(va["level"])
                elif va.get("plausible_levels"):
                    bloom_levels_found.update(va["plausible_levels"])

            if status == "INCOHERENT":
                bloom_score -= 15.0
                errors.append({
                    "category": "Bloom",
                    "severity": "HIGH",
                    "location": aa_id,
                    "problem": details,
                    "recommendation": f"Ajuster le niveau declared de {aa_id} ou modifier les verbes d'action pour correspondre au niveau visé."
                })
            elif status == "PARTIALLY_COHERENT":
                bloom_score -= 3.0
                errors.append({
                    "category": "Bloom",
                    "severity": "LOW",
                    "location": aa_id,
                    "problem": details,
                    "recommendation": f"Information : vérifier si tous les verbes coordonnés de {aa_id} s'alignent sur le niveau visé."
                })
            elif status == "AMBIGUOUS":
                errors.append({
                    "category": "Bloom",
                    "severity": "LOW",
                    "location": aa_id,
                    "problem": details,
                    "recommendation": "Vérification manuelle recommandée pour confirmer l'alignement Bloom."
                })
            elif status == "UNCHECKED" and severity == "LOW":
                errors.append({
                    "category": "Bloom",
                    "severity": "LOW",
                    "location": aa_id,
                    "problem": details,
                    "recommendation": f"Faire commencer {aa_id} par un verbe d'action observable."
                })
                    
        # Diversité Bloom
        if len(bloom_levels_found) < 2 and len(aa_items) >= 3:
            bloom_score -= 10.0
            errors.append({
                "category": "Bloom",
                "severity": "LOW",
                "location": "Section Bloom",
                "problem": "Faible diversité des niveaux de Bloom (tous les objectifs ciblent le même niveau cognitif).",
                "recommendation": "Diversifier les niveaux de Bloom pour couvrir mémorisation, application et analyse/création."
            })
    else:
        bloom_score = 50.0

    bloom_score = max(0.0, min(100.0, bloom_score))

    # ---------------------------------------------------------
    # D. Audit Cohérence Pédagogique
    # ---------------------------------------------------------
    coherence_score = 100.0
    
    eval_section_match = re.search(r"Évaluation\s*Compétence(.+?)(Références|$)", text, re.DOTALL | re.IGNORECASE)
    if eval_section_match and aa_items:
        eval_text = eval_section_match.group(1).lower()
        norm_eval = _normalize_text(eval_text)
        missing_aa_in_eval = []
        for item in aa_items:
            sig = _normalize_text(item["text"][:25])
            aa_code = item["id"].lower()
            if (not sig or sig not in norm_eval) and (aa_code not in eval_text):
                missing_aa_in_eval.append(item["id"])
        
        if missing_aa_in_eval:
            coherence_score -= 15.0 * len(missing_aa_in_eval)
            errors.append({
                "category": "Cohérence Pédagogique",
                "severity": "HIGH",
                "location": "Tableau d'évaluation",
                "problem": f"Les acquis {', '.join(missing_aa_in_eval)} ne sont pas évalués dans le tableau d'évaluation.",
                "recommendation": "Renseigner l'alignement de chaque acquis d'apprentissage dans le tableau des modalités d'évaluation."
            })
            
    has_high_bloom = any(lvl >= 5 for lvl in bloom_levels_found)
    has_only_qcm = bool(re.search(r"qcm|questionnaire|choix multiple", lower_text)) and not bool(re.search(r"projet|étude de cas|tp|mini-projet|examen pratique", lower_text))
    if has_high_bloom and has_only_qcm:
        coherence_score -= 20.0
        errors.append({
            "category": "Cohérence Pédagogique",
            "severity": "HIGH",
            "location": "Évaluation",
            "problem": "Incohérence : des objectifs de niveau supérieur (Créer/Évaluer) sont évalués uniquement par QCM.",
            "recommendation": "Ajouter des modalités d'évaluation pratiques (projets, cas pratiques, travaux pratiques)."
        })
        
    coherence_score = max(0.0, min(100.0, coherence_score))

    # ---------------------------------------------------------
    # E. Audit Qualité Linguistique
    # ---------------------------------------------------------
    language_score = 100.0
    
    leftover_english = []
    for pattern, name in ENGLISH_MARKERS:
        matches = re.findall(pattern, lower_text)
        if len(matches) > 1:
            leftover_english.append(name)
            
    if leftover_english:
        language_score -= 12.0 * len(leftover_english)
        errors.append({
            "category": "Qualité Linguistique",
            "severity": "MEDIUM",
            "location": "Document",
            "problem": f"Présence de mots/expressions en anglais résiduel dans un document en français ({', '.join(set(leftover_english))}).",
            "recommendation": "Traduire intégralement en français les termes anglais résiduels."
        })
        
    raw_lines = [l.strip() for l in text.splitlines() if len(l.strip()) > 35]
    line_counts = {}
    for l in raw_lines:
        line_counts[l] = line_counts.get(l, 0) + 1
    repeated_lines = [l for l, count in line_counts.items() if count > 1]
    if repeated_lines:
        language_score -= 10.0
        errors.append({
            "category": "Qualité Linguistique",
            "severity": "LOW",
            "location": "Document",
            "problem": "Phrases ou paragraphes identiques répétés plusieurs fois dans la fiche.",
            "recommendation": "Supprimer les paragraphes dupliqués."
        })

    language_score = max(0.0, min(100.0, language_score))

    # ---------------------------------------------------------
    # Calcul du Score Global
    # ---------------------------------------------------------
    # Pondération : Structure (25%), Objectives (20%), Bloom (20%), Coherence (15%), Language (10%), Completeness (10%)
    global_score = round(
        0.25 * structure_score +
        0.20 * aa_score +
        0.20 * bloom_score +
        0.15 * coherence_score +
        0.10 * language_score +
        0.10 * completeness_score,
        1
    )
    global_score = max(0.0, min(100.0, global_score))

    # Synthèse des recommandations
    if not errors and not recommendations:
        recommendations.append("La fiche module est conforme et présente une excellente qualité pédagogique.")
    else:
        high_severity_recs = [e["recommendation"] for e in errors if e["severity"] == "HIGH"]
        med_severity_recs = [e["recommendation"] for e in errors if e["severity"] == "MEDIUM"]
        
        recs_combined = high_severity_recs + med_severity_recs
        for r in recs_combined:
            if r not in recommendations:
                recommendations.append(r)
            if len(recommendations) >= 5:
                break
                
        if not recommendations:
            recommendations = [e["recommendation"] for e in errors[:3]]

    return {
        "global_score": round(global_score, 1),
        "structure_score": round(structure_score, 1),
        "learning_objectives_score": round(aa_score, 1),
        "bloom_score": round(bloom_score, 1),
        "pedagogical_coherence_score": round(coherence_score, 1),
        "language_score": round(language_score, 1),
        "completeness_score": round(completeness_score, 1),
        "errors_count": len(errors),
        "high_severity_count": sum(1 for e in errors if e["severity"] == "HIGH"),
        "medium_severity_count": sum(1 for e in errors if e["severity"] == "MEDIUM"),
        "low_severity_count": sum(1 for e in errors if e["severity"] == "LOW"),
        "errors": errors,
        "recommendations": list(dict.fromkeys(recommendations))
    }