import fitz  # PyMuPDF


def extract_text_from_pdf(pdf_path):
    """
    Extraire le texte d'un fichier PDF
    """

    document = fitz.open(pdf_path)

    text = ""

    for page in document:
        text += page.get_text()

    document.close()

    return text


if __name__ == "__main__":

    pdf_path = "data/big_data/ch2_hadoop.pdf"

    extracted_text = extract_text_from_pdf(pdf_path)

    print("Nombre de caractères :", len(extracted_text))

    print("\n--- Début du texte ---\n")
    with open("outputs/bigdata_ch2_hadoop.txt", "w", encoding="utf-8") as file:
        file.write(extracted_text)

    print("Texte sauvegardé avec succès.")