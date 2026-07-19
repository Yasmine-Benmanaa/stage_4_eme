from app.document_reader import extract_text
from app.text_processor import clean_text
from app.prompt_manager import (
    module_objective_prompt,
    learning_outcomes_prompt,
)
from app.ollama_service import ask_ollama


# Chemin du cours
file_path = r"data\big_data\ch2_hadoop.pdf"

print("=== 1. Extraction du document ===")
text = extract_text(file_path)
print("Nombre de caractères extraits :", len(text))

print("\n=== 2. Nettoyage NLP ===")
clean = clean_text(text)
print("Nombre de caractères après nettoyage :", len(clean))

# ==============================
# OBJECTIF DU MODULE
# ==============================

print("\n=== 3. Génération de l'objectif ===")

objective_prompt = module_objective_prompt(clean)

objective = ask_ollama(objective_prompt)

print("\n===== OBJECTIF DU MODULE =====\n")
print(objective)

# ==============================
# ACQUIS D'APPRENTISSAGE
# ==============================

print("\n=== 4. Génération des acquis d'apprentissage ===")

aa_prompt = learning_outcomes_prompt(clean)

learning_outcomes = ask_ollama(aa_prompt)

print("\n===== ACQUIS D'APPRENTISSAGE =====\n")
print(learning_outcomes)