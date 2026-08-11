"""
test_bloom_alignment.py
========================
Tests unitaires pour la gestion robuste de la taxonomie Bloom et l'alignement verbe/niveau sur les AA :
- Cas (a) : AA simple (1 verbe, 1 niveau)
- Cas (b) : AA multi-verbes coordonnés ("Expliquer et Manipuler" = niveau 3)
- Cas (c) : AA sous-lignes multiples sous le même numéro d'AA (AA5.1, AA5.2) avec leurs propres niveaux
- Cas (d) : AA avec niveau composite explicite ("3&5", "1 et 2")
- Cas (e) : Structure d'AA ambiguë (alerte LOW au lieu d'une faute HIGH par défaut)
- Non-régression : Dernier AA du tableau non délimité par un AA suivant, immédiatement suivi du Contenu Détaillé.
"""

import pytest
from app.bloom_utils import parse_aa_units, evaluate_bloom_coherence, extract_action_verbs, parse_declared_levels
from app.fiche_auditor import audit_fiche


def test_case_a_single_verb_single_level():
    """Cas (a) : 1 AA = 1 ligne = 1 verbe = 1 niveau."""
    text = "AA1 : Définir les concepts fondamentaux du Big Data (Niveau 1)"
    units = parse_aa_units(text)

    assert len(units) == 1
    assert units[0]["id"] == "AA1"
    assert units[0]["declared_levels"] == [1]

    res = evaluate_bloom_coherence(units[0])
    assert res["status"] == "COHERENT"
    assert res["severity"] is None


def test_case_b_coordinated_multi_verbs():
    """Cas (b) : 1 AA = verbes coordonnés ('Expliquer et Manipuler') = niveau 3 -> cohérent si au moins un verbe matche."""
    text = "AA2 : Expliquer et Manipuler la base de données NoSQL (Niveau 3)"
    units = parse_aa_units(text)

    assert len(units) == 1
    verbs = extract_action_verbs(units[0]["text"])
    verb_names = [v[0].lower() for v in verbs]

    assert "expliquer" in verb_names
    assert "manipuler" in verb_names

    res = evaluate_bloom_coherence(units[0])
    # 'manipuler' correspond au niveau 3 (Appliquer) -> PARTIALLY_COHERENT / COHERENT sans erreur HIGH
    assert res["status"] in ("COHERENT", "PARTIALLY_COHERENT")
    assert res["severity"] != "HIGH"
    assert "manipuler" in res["details"].lower()


def test_case_c_multi_sublines_independent_levels():
    """Cas (c) : Même code AA avec plusieurs sous-lignes et des niveaux distincts."""
    text = """
AA5 :
- Identifier et décrire l'architecture distributed (Niveau 3)
- Distinguer les modèles document et clé-valeur (Niveau 4)
"""
    units = parse_aa_units(text)

    assert len(units) == 2
    assert units[0]["sub_id"] == "AA5.1"
    assert units[0]["declared_levels"] == [3]
    assert units[1]["sub_id"] == "AA5.2"
    assert units[1]["declared_levels"] == [4]

    res0 = evaluate_bloom_coherence(units[0])
    res1 = evaluate_bloom_coherence(units[1])

    # Chaque sous-ligne est évaluée de façon strictement indépendante
    assert res0["status"] in ("COHERENT", "PARTIALLY_COHERENT")
    assert res1["status"] in ("COHERENT", "PARTIALLY_COHERENT")


def test_case_d_composite_explicit_levels():
    """Cas (d) : Niveau composite explicite ('3&5', '1 et 2')."""
    text = "AA3 : Concevoir et tester un pipeline de données (Niveau 3&5)"
    units = parse_aa_units(text)

    assert len(units) == 1
    assert units[0]["declared_levels"] == [3, 5]

    res = evaluate_bloom_coherence(units[0])
    assert res["status"] == "COHERENT"
    assert res["severity"] is None


def test_case_e_ambiguous_structure_emits_low_alert():
    """Cas (e) : Structure d'AA très ambiguë (chiffres multiples non structurés)."""
    unit = {
        "id": "AA9",
        "sub_id": "AA9",
        "text": "Module 3 avec 5 sessions et 12 exercices sans niveau",
        "declared_levels": [],
        "is_ambiguous": True
    }
    res = evaluate_bloom_coherence(unit)

    assert res["status"] == "AMBIGUOUS"
    assert res["severity"] == "LOW"
    assert "vérification manuelle" in res["details"].lower()


def test_non_regression_last_aa_followed_by_content():
    """Non-régression : Le dernier AA (ex: AA9) ne doit pas déborder sur les chapitres/ateliers/pages qui suivent."""
    text = """
## Acquis d'apprentissage

AA1 : Identifier les concepts fondamentaux du big data. (Niveau 1)
AA2 : Expliquer l'écosystème Hadoop et ses composantes. (Niveau 2)
AA9 : Proposer une stratégie de gestion de données complexes avec Neo4j. (Niveau 6)

Contenu détaillé

Chapitre 1 : Écosystème Hadoop
Atelier 1 : Prise en main d'HDFS
Situation(s) d'apprentissage : Cours intégré
Durée : 3h
Rendu(s) : Compte rendu TP

[Page 3]
[Page 4]
[Page 5]

Chapitre 2 : Bases de données NoSQL
Atelier 2 : Modélisation Neo4j
[Page 6]
"""
    units = parse_aa_units(text)

    # Il doit y avoir exactement 3 acquis extraits (AA1, AA2, AA9)
    assert len(units) == 3
    unit_ids = [u["id"] for u in units]
    assert unit_ids == ["AA1", "AA2", "AA9"]

    # Le texte de AA9 ne doit en aucun cas contenir 'Chapitre', 'Atelier', 'Page 3', etc.
    aa9_text = units[2]["text"]
    assert "Chapitre 1" not in aa9_text
    assert "Atelier 1" not in aa9_text
    assert "[Page 3]" not in aa9_text
    assert "Neo4j" in aa9_text

    # Audit global sans explosion d'erreurs ni faux positifs sur AA9
    report = audit_fiche(text)
    assert report["learning_objectives_score"] > 60.0
    assert report["bloom_score"] > 60.0
    assert report["errors_count"] < 15


def test_last_aa_followed_by_bloom_legend_line():
    """Vérifie qu'une ligne de légende Bloom (ex: * : (1 : Mémoriser, 2 : Comprendre...)) arrête l'extraction du dernier AA."""
    text = """
| AA1 | Définir les bases du NoSQL. | 1 |
| AA2 | Concevoir un schéma de données. | 6 |
| AA3 | Analyser les performances de requêtes sur MongoDB. | 4 |

* : (1 : Mémoriser, 2 : Comprendre, 3 : Appliquer, 4 : Analyser, 5 : Évaluer, 6 : Créer)

Contenu détaillé

Chapitre 1 : Introduction
"""
    from app.bloom_utils import is_bloom_legend_line
    legend_line = "* : (1 : Mémoriser, 2 : Comprendre, 3 : Appliquer, 4 : Analyser, 5 : Évaluer, 6 : Créer)"
    assert is_bloom_legend_line(legend_line) is True

    units = parse_aa_units(text)
    assert len(units) == 3
    aa3_text = units[2]["text"]
    assert "Mémoriser" not in aa3_text
    assert "Comprendre" not in aa3_text
    assert "MongoDB" in aa3_text


def test_proper_noun_technical_acronym_not_flagged_as_truncated():
    """Vérifie qu'un AA se terminant par un nom propre / acronyme technique (MongoDB, Hadoop, MySQL, REST) n'est PAS tronqué."""
    from app.bloom_utils import is_aa_truncated

    text_mongodb = "AA6 : Concevoir des index avancés en MongoDB."
    text_hadoop = "AA2 : Expliquer l'écosystème Hadoop."
    text_mysql = "AA3 : Interroger les tables sous MySQL."
    text_rest = "AA4 : Développer des services REST."

    assert is_aa_truncated(text_mongodb) is False
    assert is_aa_truncated(text_hadoop) is False
    assert is_aa_truncated(text_mysql) is False
    assert is_aa_truncated(text_rest) is False


def test_truly_truncated_aa_is_flagged():
    """Vérifie qu'un AA fini par un mot-outil (préposition, article, conjonction) est bien détecté comme tronqué."""
    from app.bloom_utils import is_aa_truncated

    text_prep = "AA4 : Optimiser la gestion de."
    text_conj = "AA5 : Traiter les données et"
    text_dots = "AA1 : Identifier les caractéristiques du big data (volume..."

    assert is_aa_truncated(text_prep) is True
    assert is_aa_truncated(text_conj) is True
    assert is_aa_truncated(text_dots) is True


def test_multiline_aa_statement_concatenation():
    """Problème 1 : Vérifie qu'un AA étalé sur 3 lignes physiques est concaténé intégralement et son verbe initial extrait."""
    text = """
AA5
Identifier et décrire les principes
de modélisation NoSQL document
dans une application web.
Niveau 3
"""
    units = parse_aa_units(text)
    assert len(units) == 1
    unit = units[0]

    assert unit["id"] == "AA5"
    assert "Identifier et décrire les principes de modélisation NoSQL document dans une application web." in unit["text"]
    assert unit["declared_levels"] == [3]

    verbs = extract_action_verbs(unit["text"])
    verb_names = [v[0].lower() for v in verbs]
    assert "identifier" in verb_names

    res = evaluate_bloom_coherence(unit)
    assert res["status"] in ("COHERENT", "PARTIALLY_COHERENT")
    assert res["severity"] is None or res["severity"] == "LOW"


def test_generalized_technical_terms_truncation_exception():
    """Problème 2 : Vérifie les exceptions de troncature pour camelCase, majuscules, acronymes et whitelist."""
    from app.bloom_utils import is_aa_truncated

    terms = [
        "AA1 : Développer des scripts en JavaScript.",
        "AA2 : Administrer des bases PostgreSQL.",
        "AA3 : Configurer des politiques de sécurité avec IPsec.",
        "AA4 : Optimiser les requêtes sous SQL.",
        "AA5 : Traiter les paquets avec TCP/IP.",
        "AA6 : Structurer la page avec HTML5.",
        "AA7 : Implémenter le contrôle d'accès RBAC."
    ]

    for item in terms:
        assert is_aa_truncated(item) is False, f"Faux positif de troncature sur: {item}"


def test_multiverb_coherence_scenarios():
    """Test des 3 scénarios multi-verbes :
    1. Premier verbe non cohérent mais second verbe oui -> non signalé HIGH.
    2. Aucun verbe cohérent -> alerte HIGH citant tous les verbes.
    3. Verbe unique simple -> comportement inchangé.
    """
    # 1. Premier verbe (expliquer=2) non cohérent avec 3, second verbe (manipuler=3) oui
    text_partially = "AA1 : Expliquer et Manipuler la base NoSQL. (Niveau 3)"
    units1 = parse_aa_units(text_partially)
    res1 = evaluate_bloom_coherence(units1[0])
    assert res1["status"] in ("COHERENT", "PARTIALLY_COHERENT")
    assert res1["severity"] != "HIGH"
    assert "manipuler" in res1["details"].lower()

    # 2. Deux verbes (définir=1, citer=1) dont aucun ne correspond au niveau 5
    text_incoherent = "AA2 : Définir et Citer les concepts avancés. (Niveau 5)"
    units2 = parse_aa_units(text_incoherent)
    res2 = evaluate_bloom_coherence(units2[0])
    assert res2["status"] == "INCOHERENT"
    assert res2["severity"] == "HIGH"
    assert "définir" in res2["details"].lower()
    assert "citer" in res2["details"].lower()

    # 3. Verbe unique simple (définir=1) avec niveau 1
    text_single = "AA3 : Définir les concepts de base du réseau. (Niveau 1)"
    units3 = parse_aa_units(text_single)
    res3 = evaluate_bloom_coherence(units3[0])
    assert res3["status"] == "COHERENT"
    assert res3["severity"] is None



