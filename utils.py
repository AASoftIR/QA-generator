import PyPDF2
import io

def extract_text_from_pdf(file_storage):
    try:
        pdf_reader = PyPDF2.PdfReader(file_storage)
        text = ""
        for page in pdf_reader.pages:
            text += page.extract_text() + "\n"
        return text
    except Exception as e:
        print(f"Error reading PDF: {e}")
        return None
