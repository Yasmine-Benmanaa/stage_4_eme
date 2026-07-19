from pathlib import Path

content = '''from app.module_generator import generate_module_from_sources


def main():
    source_path = "data/big_data"
    result = generate_module_from_sources(source_path)

    print("=== Résultat du POC module ===")
    print(f"Source : {result['source_path']}")
    print(f"Nombre de documents analysés : {result['documents_count']}")
    print("\n--- Objectif du module ---\n")
    print(result["module_objective"])
    print("\n--- Acquis d'apprentissage ---\n")
    print(result["learning_outcomes"])


if __name__ == "__main__":
    main()
'''

path = Path('app/main.py')
path.write_text(content, encoding='utf-8')
print('updated', path)
