import re
import unicodedata

def clean_text(text: str) -> str:
    """Normalize unicode, whitespace, and remove non-printable characters."""
    if not text:
        return ""
    # Unicode NFC normalization
    text = unicodedata.normalize("NFC", text)
    # Replace non-breaking spaces and unusual whitespace
    text = text.replace("\u00a0", " ").replace("\r\n", "\n").replace("\r", "\n")
    # Remove control characters except standard whitespace
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]", "", text)
    # Normalize multiple blank lines to double newline
    text = re.sub(r"\n{3,}", "\n\n", text)
    # Normalize excessive horizontal whitespace
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()
