import re

def clean_text(text):
    """
    Nettoie le texte extrait d'un support de cours.
    """

    # Remplacer les tabulations par un espace
    text = text.replace("\t", " ")

    # Supprimer les espaces multiples
    text = re.sub(r" +", " ", text)

    # Supprimer les lignes vides répétées
    text = re.sub(r"\n\s*\n+", "\n\n", text)

    # Supprimer les espaces en début et fin
    text = text.strip()

    return text
if __name__ == "__main__":

    sample = """

    Hadoop      est    un framework.

        Il permet de traiter

    de grandes données.


    """

    print(clean_text(sample))