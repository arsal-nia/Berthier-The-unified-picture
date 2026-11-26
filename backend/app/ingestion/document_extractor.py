import os
from typing import List

class ExtractedSection:
    def __init__(self, text: str, page_number: int = None, heading: str = None):
        self.text = text
        self.page_number = page_number
        self.heading = heading

class DocumentExtractor:
    def extract(self, file_path: str) -> List[ExtractedSection]:
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"File not found: {file_path}")

        ext = os.path.splitext(file_path)[1].lower()
        if ext == ".pdf":
            return self._extract_pdf(file_path)
        elif ext == ".docx":
            return self._extract_docx(file_path)
        elif ext == ".pptx":
            return self._extract_pptx(file_path)
        elif ext == ".txt":
            return self._extract_txt(file_path)
        else:
            raise ValueError(f"Unsupported file extension: {ext}")

    def _extract_pdf(self, file_path: str) -> List[ExtractedSection]:
        import pypdf
        sections = []
        reader = pypdf.PdfReader(file_path)
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception:
                raise ValueError("PDF file is password-protected/encrypted and cannot be extracted.")
        for idx, page in enumerate(reader.pages):
            text = page.extract_text() or ""
            text = text.strip()
            if text:
                sections.append(ExtractedSection(text=text, page_number=idx + 1))
        return sections

    def _extract_docx(self, file_path: str) -> List[ExtractedSection]:
        import docx
        doc = docx.Document(file_path)
        sections = []
        current_heading = None
        current_paras = []

        for p in doc.paragraphs:
            text = p.text.strip()
            if not text:
                continue
            if p.style and p.style.name.startswith("Heading"):
                if current_paras:
                    sections.append(ExtractedSection(text="\n".join(current_paras), heading=current_heading))
                    current_paras = []
                current_heading = text
            else:
                current_paras.append(text)

        if current_paras:
            sections.append(ExtractedSection(text="\n".join(current_paras), heading=current_heading))

        for table in doc.tables:
            rows = []
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if cells:
                    rows.append(" | ".join(cells))
            if rows:
                sections.append(ExtractedSection(text="\n".join(rows), heading=current_heading))

        return sections

    def _extract_pptx(self, file_path: str) -> List[ExtractedSection]:
        import pptx
        prs = pptx.Presentation(file_path)
        sections = []
        for idx, slide in enumerate(prs.slides):
            slide_texts = []
            for shape in slide.shapes:
                if hasattr(shape, "text") and shape.text:
                    clean = shape.text.strip()
                    if clean:
                        slide_texts.append(clean)
            if slide_texts:
                sections.append(ExtractedSection(text="\n".join(slide_texts), page_number=idx + 1))
        return sections

    def _extract_txt(self, file_path: str) -> List[ExtractedSection]:
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            content = f.read().strip()
        return [ExtractedSection(text=content)] if content else []

document_extractor = DocumentExtractor()
