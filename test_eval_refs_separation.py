#!/usr/bin/env python3
"""
Test to ensure evaluation and bibliographic references stay strictly separated.
This prevents the issue where references were being treated as competencies.
"""

from app.document_reader import extract_text
from app.fiche_extractor import extract_fiche_data
from pathlib import Path
import sys

def test_evaluation_references_separation():
    """Test that evaluation competencies and references are properly separated."""
    
    pdf_path = r'data/base_de_donne/Fiche module DBA 2024-2025.pdf'
    raw_text = extract_text(pdf_path)
    data = extract_fiche_data(raw_text, pdf_path)
    
    eval_rows = data.get('evaluation', [])
    references = data.get('references', [])
    
    print("=" * 80)
    print("TEST: Evaluation/References Separation")
    print("=" * 80)
    
    # Test 1: Count verification
    print(f"\n✓ Test 1: Count Verification")
    print(f"  - Evaluation competencies: {len(eval_rows)}")
    print(f"  - Bibliographic references: {len(references)}")
    
    if len(eval_rows) == 0:
        print("  ✗ FAIL: No evaluation rows extracted")
        return False
    if len(references) == 0:
        print("  ✗ WARN: No references extracted (may be expected)")
    
    # Test 2: Verify all evaluation rows are valid competencies
    print(f"\n✓ Test 2: Evaluation Row Validation")
    reference_keywords = {
        'isbn', 'issn', 'doi', 'edition', 'publisher', 'published',
        'release', 'version', 'support', 'certif', 'reference',
        'ouvrage', 'édition', 'éditions', 'gualino', 'ellipses'
    }
    
    invalid_competencies = []
    for i, ev in enumerate(eval_rows, 1):
        competence = ev.get('competence', '').lower()
        
        # Check for reference keywords in competency text
        found_keywords = [kw for kw in reference_keywords if kw in competence]
        if found_keywords:
            invalid_competencies.append((i, ev.get('competence', ''), found_keywords))
            print(f"  ✗ Row {i} contains reference keywords {found_keywords}: {ev.get('competence', '')[:60]}")
    
    if invalid_competencies:
        print(f"  ✗ FAIL: {len(invalid_competencies)} evaluation rows contain reference keywords")
        return False
    
    print(f"  ✓ All {len(eval_rows)} evaluation rows are valid competencies")
    
    # Test 3: Verify all evaluation rows have proper structure
    print(f"\n✓ Test 3: Evaluation Row Structure")
    required_fields = {'competence', 'oral', 'written', 'homework', 'presentation', 'tp', 'project'}
    
    for i, ev in enumerate(eval_rows, 1):
        missing_fields = required_fields - set(ev.keys())
        if missing_fields:
            print(f"  ✗ Row {i} missing fields: {missing_fields}")
            return False
    
    print(f"  ✓ All {len(eval_rows)} evaluation rows have complete structure")
    
    # Test 4: Verify references are strings, not dicts
    print(f"\n✓ Test 4: Reference Format")
    for i, ref in enumerate(references, 1):
        if not isinstance(ref, str):
            print(f"  ✗ Reference {i} is not a string: {type(ref)}")
            return False
        if len(ref) < 5:
            print(f"  ✗ Reference {i} is too short: {ref}")
            return False
    
    print(f"  ✓ All {len(references)} references have correct format")
    
    # Test 5: Boundary check - no references should appear in evaluation
    print(f"\n✓ Test 5: Boundary Integrity")
    
    for i, ev in enumerate(eval_rows, 1):
        competence = ev.get('competence', '')
        # Check if this looks like a reference entry (has ref codes, ISBNs, etc.)
        if any(pattern in competence for pattern in ['D50', 'ISBN', 'Support', 'Certif', 'Release']):
            print(f"  ✗ Row {i} looks like a reference: {competence[:70]}")
            return False
    
    print(f"  ✓ No references found in evaluation table")
    
    # Test 6: Completeness check
    print(f"\n✓ Test 6: Data Completeness")
    if len(eval_rows) < 5:
        print(f"  ⚠ Warning: Only {len(eval_rows)} competencies (expected >= 5)")
    else:
        print(f"  ✓ Found {len(eval_rows)} competencies (meets minimum)")
    
    print("\n" + "=" * 80)
    print("✅ ALL TESTS PASSED")
    print("=" * 80)
    print(f"\nSummary:")
    print(f"  - {len(eval_rows)} valid evaluation competencies extracted")
    print(f"  - {len(references)} bibliographic references extracted")
    print(f"  - Evaluation and references properly separated")
    print(f"  - No cross-contamination between sections")
    
    return True

if __name__ == '__main__':
    success = test_evaluation_references_separation()
    sys.exit(0 if success else 1)
