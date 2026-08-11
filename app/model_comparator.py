"""
model_comparator.py
===================
Module de comparaison automatisée entre fiches modules générées par Mistral et Qwen2.5 (Module 2).
Évalue et compare la QUALITÉ PÉDAGOGIQUE sur 6 critères /100 :
  1. Fidelity Score (30%) : Fidélité au support de cours / absence d'hallucinations
  2. Structure Score (20%) : Présence des sections, organisation, chapitres, références réelles
  3. Learning Objectives Score (15%) : Clarté, complétude, absence de troncatures
  4. Bloom Score (15%) : Détection des verbes, cohérence verbe/niveau déclaré, diversité Bloom
  5. Pedagogical Coherence Score (10%) : Alignement chaîne objectifs -> contenu -> évaluation
  6. Language Quality Score (10%) : Clarté, absence de répétitions et d'anglais résiduel

Calcule le Score Qualité Global pondéré et génère une explication textuelle automatique
du modèle recommandé.

Le temps d'exécution (Module 3) est fourni à titre indicatif séparément
et NE DOIT PAS influer sur le calcul des scores de qualité.

NOTE D'IMPLÉMENTATION : ce module ne réimplémente aucune logique d'extraction ou
d'audit — il délègue entièrement à app.fiche_auditor.audit_fiche(), qui centralise
l'extraction des acquis d'apprentissage (parse_aa_items) et l'évaluation Bloom
(evaluate_bloom_coherence). Toute correction apportée à fiche_auditor.py ou
bloom_utils.py bénéficie donc automatiquement à ce module, sans duplication.
"""

import re
import logging
from collections import Counter
from typing import Dict, List, Any, Optional, Tuple
from pathlib import Path

from app.fiche_auditor import audit_fiche, extract_content, parse_aa_items
from app.time_instrumenter import StageTimer

logger = logging.getLogger(__name__)

# Seuil minimal (en caractères) sous lequel un texte de support de cours extrait
# est considéré suspect (probable échec d'extraction sur un ou plusieurs fichiers,
# fichier vide, ou PDF scanné sans OCR). Sert uniquement à signaler le problème
# dans le rapport, sans jamais bloquer le calcul.
MIN_EXPECTED_SUPPORT_CHARS_PER_FILE = 500


def _extract_support_text(course_support_input: Any) -> Tuple[Optional[str], Dict[str, Any]]:
    """
    Extrait et concatène le texte d'un support de cours pouvant être un fichier
    unique ou une liste de fichiers (plusieurs chapitres PDF/DOCX).

    Contrairement à l'ancienne version qui concaténait silencieusement les
    extractions sans jamais vérifier leur contenu, cette fonction consigne le
    résultat de CHAQUE fichier individuellement (longueur extraite, succès ou
    échec), afin qu'un support mal extrait soit immédiatement visible dans le
    rapport de comparaison plutôt que de produire un Fidelity Score anormalement
    bas et non expliqué.

    Retourne : (texte_concaténé_ou_None, diagnostic)
    diagnostic contient : files_provided, files_extracted_ok, files_suspect,
    total_chars, per_file_details (liste de {source, chars, status}).
    """
    if not course_support_input:
        return None, {
            "files_provided": 0,
            "files_extracted_ok": 0,
            "files_suspect": 0,
            "total_chars": 0,
            "per_file_details": [],
        }

    sources = list(course_support_input) if isinstance(course_support_input, (list, tuple)) else [course_support_input]

    extracted_parts: List[str] = []
    per_file_details: List[Dict[str, Any]] = []
    files_ok = 0
    files_suspect = 0

    for src in sources:
        if not src:
            continue
        try:
            piece = extract_content(src)
        except Exception as exc:
            logger.warning("Échec d'extraction du support de cours '%s' : %s", src, exc)
            piece = ""

        piece = piece or ""
        char_count = len(piece.strip())

        if char_count == 0:
            status = "ECHEC_VIDE"
            files_suspect += 1
            logger.warning(
                "Support de cours '%s' : extraction vide (0 caractère). "
                "Fichier corrompu, PDF scanné sans OCR, ou chemin invalide.", src
            )
        elif char_count < MIN_EXPECTED_SUPPORT_CHARS_PER_FILE:
            status = "SUSPECT_TROP_COURT"
            files_suspect += 1
            logger.warning(
                "Support de cours '%s' : extraction anormalement courte (%d caractères, "
                "seuil attendu >= %d). Vérifier la qualité de l'extraction.",
                src, char_count, MIN_EXPECTED_SUPPORT_CHARS_PER_FILE
            )
        else:
            status = "OK"
            files_ok += 1

        per_file_details.append({"source": str(src), "chars": char_count, "status": status})
        if piece.strip():
            extracted_parts.append(piece)

    combined = "\n\n".join(extracted_parts) if extracted_parts else None

    diagnostic = {
        "files_provided": len(sources),
        "files_extracted_ok": files_ok,
        "files_suspect": files_suspect,
        "total_chars": len(combined) if combined else 0,
        "per_file_details": per_file_details,
    }

    if files_suspect > 0:
        logger.warning(
            "Support de cours : %d fichier(s) sur %d ont une extraction suspecte "
            "(vide ou trop courte). Le Fidelity Score calculé à partir de ce support "
            "peut être artificiellement bas et peu fiable.", files_suspect, len(sources)
        )

    return combined, diagnostic


def evaluate_single_fiche(content_or_path: str, course_support_text: Optional[str] = None) -> Dict[str, Any]:
    """
    Évalue une fiche module sur les 6 critères de qualité pédagogique.
    """
    text = extract_content(content_or_path)
    audit_res = audit_fiche(text)
    
    # 1. Fidelity Score (30%)
    #
    # CONCEPTION (v3) — Métrique combinée Précision + Couverture Thématique
    # -----------------------------------------------------------------------
    # L'ancienne formule utilisait un RAPPEL PUR :
    #   overlap = mots_communs / mots_uniques_du_SUPPORT
    # Ce ratio est structurellement proche de 0 dès que le support est
    # volumineux (plusieurs chapitres PDF = des milliers de mots uniques),
    # indépendamment de la vraie fidélité de la fiche. Un support de 80 000
    # caractères avec 4 chapitres peut contenir 3 000+ mots uniques ; une
    # fiche synthétique de 600 mots ne peut mécaniquement en couvrir que 3–6%,
    # même si elle est parfaitement fidèle et sans la moindre hallucination.
    #
    # La nouvelle formule corrige ce défaut en deux composantes :
    #
    #   a) PRÉCISION (poids 70%) — fraction du vocabulaire substantiel de la
    #      FICHE ancrée dans le support de cours :
    #        precision = mots_communs / mots_uniques_de_la_FICHE
    #      C'est un indicateur direct d'hallucination : si la fiche invente du
    #      contenu absent du support, precision chute immédiatement. Elle est
    #      indépendante de la taille du support source.
    #
    #   b) COUVERTURE THÉMATIQUE (poids 30%) — rappel restreint aux mots-clés
    #      FRÉQUENTS du support (apparaissant >= MIN_KEYWORD_FREQ fois) :
    #        thematic_coverage = mots_freq_communs / mots_freq_support
    #      Les mots fréquents représentent les thèmes centraux du cours
    #      (algorithmes, structures de données, concepts juridiques récurrents…)
    #      et non les détails ponctuels cités une seule fois (exemples, noms
    #      propres isolés, références bibliographiques spécifiques). Cela évite
    #      de pénaliser une fiche synthétique pour ne pas avoir repris des
    #      détails anecdotiques, tout en vérifiant qu'elle couvre les thèmes
    #      structurants du cours.
    #
    #   Score combiné :
    #     fidelity_score = min(100, (0.7 * precision + 0.3 * thematic_coverage) * 100)
    #
    # word_overlap_ratio_percent (ancien rappel brut) est conservé à titre
    # purement diagnostique dans le résultat, pour traçabilité.

    # Seuil de fréquence minimal pour qu'un mot soit considéré comme un
    # mot-clé thématique du support (apparaît au moins N fois dans le texte brut).
    MIN_KEYWORD_FREQ = 3

    fidelity_score = 90.0
    word_overlap_ratio: Optional[float] = None       # rappel brut, conservé pour diagnostic
    precision_ratio: Optional[float] = None          # nouvelle métrique principale
    thematic_coverage_ratio: Optional[float] = None  # couverture mots-clés fréquents
    support_unique_word_count: Optional[int] = None
    key_support_word_count: Optional[int] = None     # nb mots-clés fréquents du support
    fidelity_reliable = True

    if course_support_text and course_support_text.strip():
        # Mots bruts du support (avec répétitions) pour compter les fréquences
        support_word_list = re.findall(r"\b[A-Za-zÀ-ÿ]{4,}\b", course_support_text.lower())
        support_words = set(support_word_list)
        fiche_words = set(re.findall(r"\b[A-Za-zÀ-ÿ]{4,}\b", text.lower()))
        common_words = support_words.intersection(fiche_words)

        support_unique_word_count = len(support_words)

        # --- a) PRÉCISION (indicateur principal d'hallucination) ---
        if fiche_words:
            precision = len(common_words) / len(fiche_words)
            precision_ratio = round(precision * 100, 1)
        else:
            precision = 0.0
            precision_ratio = 0.0

        # --- b) COUVERTURE THÉMATIQUE (rappel sur mots-clés fréquents) ---
        support_freq = Counter(support_word_list)
        key_support_words = {w for w, cnt in support_freq.items() if cnt >= MIN_KEYWORD_FREQ}
        key_support_word_count = len(key_support_words)
        if key_support_words:
            thematic_coverage = len(key_support_words.intersection(fiche_words)) / len(key_support_words)
        else:
            # Support trop court pour avoir des mots fréquents : on replie sur la précision
            thematic_coverage = precision
        thematic_coverage_ratio = round(thematic_coverage * 100, 1)

        # --- Score combiné ---
        fidelity_score = round(min(100.0, (0.7 * precision + 0.3 * thematic_coverage) * 100), 1)

        # Conserver l'ancien rappel brut à titre diagnostique uniquement
        if support_words:
            old_recall = len(common_words) / len(support_words)
            word_overlap_ratio = round(old_recall * 100, 1)

        # Un support avec très peu de mots uniques (ou trop peu de mots fréquents)
        # rend le calcul statistiquement peu fiable : signalement sans blocage.
        if support_unique_word_count < 30:
            fidelity_reliable = False
            logger.warning(
                "Fidelity Score calculé sur seulement %d mots-clés uniques du "
                "support de cours : résultat statistiquement peu fiable.",
                support_unique_word_count
            )
        elif key_support_word_count < 10:
            logger.info(
                "Support de cours : seulement %d mots-clés fréquents (seuil >= %d occ.). "
                "La couverture thématique est calculée sur un échantillon réduit.",
                key_support_word_count, MIN_KEYWORD_FREQ
            )
    else:
        # Sans support fourni : déduction selon présence de termes concrets vs placeholders
        if audit_res["completeness_score"] < 60:
            fidelity_score -= 20
        if audit_res["structure_score"] < 70:
            fidelity_score -= 15

    fidelity_score = max(0.0, min(100.0, fidelity_score))
    
    # 2. Structure Score (20%)
    structure_score = audit_res["structure_score"]
    
    # 3. Learning Objectives Score (15%)
    learning_objectives_score = audit_res["learning_objectives_score"]
    
    # 4. Bloom Score (15%)
    bloom_score = audit_res["bloom_score"]
    
    # 5. Pedagogical Coherence Score (10%)
    pedagogical_coherence_score = audit_res["pedagogical_coherence_score"]
    
    # 6. Language Quality Score (10%)
    language_score = audit_res["language_score"]
    
    # Final Score Pondéré
    final_quality_score = round(
        0.30 * fidelity_score +
        0.20 * structure_score +
        0.15 * learning_objectives_score +
        0.15 * bloom_score +
        0.10 * pedagogical_coherence_score +
        0.10 * language_score,
        1
    )
    
    return {
        "final_quality_score": final_quality_score,
        "fidelity_score": fidelity_score,
        # Nouvelles métriques détaillées du Fidelity Score
        "precision_ratio_percent": precision_ratio,
        "thematic_coverage_ratio_percent": thematic_coverage_ratio,
        # Diagnostics
        "word_overlap_ratio_percent": word_overlap_ratio,       # ancien rappel brut, purement diagnostique
        "support_unique_word_count": support_unique_word_count,
        "key_support_word_count": key_support_word_count,
        "fidelity_reliable": fidelity_reliable,
        "structure_score": structure_score,
        "learning_objectives_score": learning_objectives_score,
        "bloom_score": bloom_score,
        "pedagogical_coherence_score": pedagogical_coherence_score,
        "language_score": language_score,
        "audit_details": audit_res
    }


def _summarize_bloom_errors(audit_res: Dict[str, Any]) -> Dict[str, Any]:
    """
    Construit un résumé lisible des signalements Bloom d'une fiche, à partir
    de la liste d'erreurs déjà produite par audit_fiche (catégorie "Bloom").

    Remplace l'ancien champ trompeur "coherent_verbs" (qui ne contenait en
    réalité qu'une copie du bloom_score, pas une liste de verbes) par un
    décompte réel des signalements par sévérité, plus utile pour comprendre
    en un coup d'œil pourquoi un modèle obtient tel bloom_score.
    """
    bloom_errors = [e for e in audit_res.get("errors", []) if e.get("category") == "Bloom"]
    return {
        "bloom_score": audit_res.get("bloom_score"),
        "incoherent_count": sum(1 for e in bloom_errors if e.get("severity") == "HIGH"),
        "partially_coherent_count": sum(1 for e in bloom_errors if e.get("severity") == "LOW" and "declared" in e.get("problem", "").lower()),
        "unchecked_or_ambiguous_count": sum(1 for e in bloom_errors if e.get("severity") == "LOW"),
        "total_bloom_flags": len(bloom_errors),
        "details": bloom_errors,
    }


def compare_fiches(
    mistral_input: str,
    qwen_input: str,
    course_support_input: Optional[str] = None,
    mistral_time_ms: Optional[float] = None,
    qwen_time_ms: Optional[float] = None
) -> Dict[str, Any]:
    """
    Compare deux fiches module (Mistral vs Qwen2.5) pour la même matière.
    Retourne le rapport de comparaison structuré.

    Le support de cours (fichier unique ou liste de plusieurs chapitres) est
    extrait via _extract_support_text(), qui consigne l'état de chaque fichier
    individuellement. Le diagnostic est inclus dans le rapport retourné
    (clé "support_extraction_diagnostic") pour que tout échec d'extraction sur
    un support multi-fichiers soit immédiatement visible, sans avoir à
    ré-analyser une comparaison suspecte a posteriori.
    """
    course_support_text, support_diagnostic = _extract_support_text(course_support_input)

    mistral_eval = evaluate_single_fiche(mistral_input, course_support_text)
    qwen_eval = evaluate_single_fiche(qwen_input, course_support_text)
    
    m_score = mistral_eval["final_quality_score"]
    q_score = qwen_eval["final_quality_score"]
    
    if q_score > m_score:
        winner = "Qwen2.5"
        diff = round(q_score - m_score, 1)
    elif m_score > q_score:
        winner = "Mistral"
        diff = round(m_score - q_score, 1)
    else:
        winner = "Égalité"
        diff = 0.0

    # Génération automatique d'une explication pédagogique
    explanation_parts = []
    if winner != "Égalité":
        winning_eval = qwen_eval if winner == "Qwen2.5" else mistral_eval
        losing_eval = mistral_eval if winner == "Qwen2.5" else qwen_eval
        
        advantages = []
        if winning_eval["fidelity_score"] > losing_eval["fidelity_score"]:
            advantages.append("une meilleure fidélité au support")
        if winning_eval["learning_objectives_score"] > losing_eval["learning_objectives_score"]:
            advantages.append("une meilleure formulation des acquis d'apprentissage")
        if winning_eval["bloom_score"] > losing_eval["bloom_score"]:
            advantages.append("une plus grande cohérence avec la taxonomie de Bloom")
        if winning_eval["pedagogical_coherence_score"] > losing_eval["pedagogical_coherence_score"]:
            advantages.append("une meilleure cohérence pédagogique entre objectifs et évaluation")
        if winning_eval["structure_score"] > losing_eval["structure_score"]:
            advantages.append("une structure plus rigoureuse et complète")
        if winning_eval["language_score"] > losing_eval["language_score"]:
            advantages.append("une meilleure qualité linguistique et clarté de rédaction")
            
        if advantages:
            explanation = f"{winner} obtient le meilleur score qualité global ({winning_eval['final_quality_score']} vs {losing_eval['final_quality_score']}) grâce à " + ", ".join(advantages) + "."
        else:
            explanation = f"{winner} devance légèrement l'autre modèle avec un score qualité global de {winning_eval['final_quality_score']} contre {losing_eval['final_quality_score']}."
    else:
        explanation = "Les deux modèles affichent une qualité pédagogique équivalente sur l'ensemble des 6 critères."

    # Alerte automatique si le support de cours semble mal extrait ou trop
    # limité pour rendre le Fidelity Score fiable : évite de présenter un
    # score de fidélité comme discriminant s'il repose sur une extraction
    # suspecte (fichier vide, PDF non extractible, support trop court).
    fidelity_warning = None
    if course_support_input:
        if support_diagnostic["files_suspect"] > 0:
            fidelity_warning = (
                f"Attention : {support_diagnostic['files_suspect']} fichier(s) sur "
                f"{support_diagnostic['files_provided']} du support de cours n'ont pas pu être "
                f"extraits correctement (vides ou anormalement courts). Le Fidelity Score "
                f"peut être artificiellement bas et ne doit pas être interprété comme "
                f"discriminant tant que l'extraction du support n'est pas corrigée."
            )
        elif not mistral_eval.get("fidelity_reliable", True) or not qwen_eval.get("fidelity_reliable", True):
            fidelity_warning = (
                "Attention : le support de cours fourni contient très peu de mots-clés "
                "uniques exploitables. Le Fidelity Score est peu significatif statistiquement "
                "sur ce cas et ne doit pas être interprété comme fortement discriminant."
            )

    if fidelity_warning:
        explanation = explanation + " " + fidelity_warning

    return {
        "recommended_model": winner,
        "score_difference": diff,
        "explanation": explanation,
        "fidelity_warning": fidelity_warning,
        "support_extraction_diagnostic": support_diagnostic,
        "comparison_table": {
            "fidelity_score": {"mistral": mistral_eval["fidelity_score"], "qwen": qwen_eval["fidelity_score"]},
            # Composantes détaillées du Fidelity Score (auditables indépendamment)
            "precision_ratio_percent": {
                "mistral": mistral_eval["precision_ratio_percent"],
                "qwen": qwen_eval["precision_ratio_percent"],
            },
            "thematic_coverage_ratio_percent": {
                "mistral": mistral_eval["thematic_coverage_ratio_percent"],
                "qwen": qwen_eval["thematic_coverage_ratio_percent"],
            },
            # Ancien rappel brut conservé à titre diagnostique
            "word_overlap_ratio_percent": {
                "mistral": mistral_eval["word_overlap_ratio_percent"],
                "qwen": qwen_eval["word_overlap_ratio_percent"],
            },
            "structure_score": {"mistral": mistral_eval["structure_score"], "qwen": qwen_eval["structure_score"]},
            "learning_objectives_score": {"mistral": mistral_eval["learning_objectives_score"], "qwen": qwen_eval["learning_objectives_score"]},
            "bloom_score": {"mistral": mistral_eval["bloom_score"], "qwen": qwen_eval["bloom_score"]},
            "pedagogical_coherence_score": {"mistral": mistral_eval["pedagogical_coherence_score"], "qwen": qwen_eval["pedagogical_coherence_score"]},
            "language_score": {"mistral": mistral_eval["language_score"], "qwen": qwen_eval["language_score"]},
            "final_quality_score": {"mistral": m_score, "qwen": q_score}
        },
        "bloom_section": {
            "mistral": _summarize_bloom_errors(mistral_eval["audit_details"]),
            "qwen": _summarize_bloom_errors(qwen_eval["audit_details"]),
        },
        "execution_times_indicative": {
            "mistral_time_ms": mistral_time_ms,
            "qwen_time_ms": qwen_time_ms,
            "unit": "ms",
            "note": "Temps d'exécution fourni par le Module 3 à titre indicatif. Exclu du calcul des scores de qualité."
        },
        "details": {
            "mistral": mistral_eval,
            "qwen": qwen_eval
        }
    }

def compare_batch(pairs: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Effectue une comparaison batch sur plusieurs matières.
    'pairs' contient une liste de dict : {"subject": str, "mistral_file": str, "qwen_file": str, "support_file": str optional}
    """
    results = []
    mistral_scores = []
    qwen_scores = []
    mistral_bloom_scores = []
    qwen_bloom_scores = []
    wins = {"Mistral": 0, "Qwen2.5": 0, "Égalité": 0}
    
    for pair in pairs:
        subject = pair.get("subject", "Matière")
        comp = compare_fiches(
            mistral_input=pair["mistral_file"],
            qwen_input=pair["qwen_file"],
            course_support_input=pair.get("support_file"),
            mistral_time_ms=pair.get("mistral_time_ms"),
            qwen_time_ms=pair.get("qwen_time_ms")
        )
        comp["subject"] = subject
        results.append(comp)
        
        m_score = comp["comparison_table"]["final_quality_score"]["mistral"]
        q_score = comp["comparison_table"]["final_quality_score"]["qwen"]
        m_bloom = comp["comparison_table"]["bloom_score"]["mistral"]
        q_bloom = comp["comparison_table"]["bloom_score"]["qwen"]
        
        mistral_scores.append(m_score)
        qwen_scores.append(q_score)
        mistral_bloom_scores.append(m_bloom)
        qwen_bloom_scores.append(q_bloom)
        wins[comp["recommended_model"]] += 1

    count = len(pairs) if pairs else 1
    avg_mistral_global = round(sum(mistral_scores) / count, 1)
    avg_qwen_global = round(sum(qwen_scores) / count, 1)
    avg_mistral_bloom = round(sum(mistral_bloom_scores) / count, 1)
    avg_qwen_bloom = round(sum(qwen_bloom_scores) / count, 1)
    
    overall_winner = "Qwen2.5" if avg_qwen_global > avg_mistral_global else ("Mistral" if avg_mistral_global > avg_qwen_global else "Égalité")

    return {
        "total_subjects_compared": len(pairs),
        "overall_recommended_model": overall_winner,
        "aggregated_summary": {
            "avg_global_quality_score": {
                "mistral": avg_mistral_global,
                "qwen": avg_qwen_global
            },
            "avg_bloom_score": {
                "mistral": avg_mistral_bloom,
                "qwen": avg_qwen_bloom
            },
            "win_distribution": wins
        },
        "subject_results": results
    }