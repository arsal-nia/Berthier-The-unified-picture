import ipaddress
import os
import re
import socket
from urllib.parse import urlparse
from fastapi import HTTPException

ALLOWED_DOCUMENT_EXTENSIONS = {".pdf", ".docx", ".txt", ".pptx"}
MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024  # 50 MB

def sanitize_filename(filename: str) -> str:
    """Sanitize filename to prevent directory traversal or unsafe path characters."""
    base = os.path.basename(filename)
    clean = re.sub(r"[^a-zA-Z0-9_\-\.]", "_", base)
    if not clean or clean.startswith("."):
        clean = f"doc_{clean}"
    return clean

def validate_file_extension(filename: str) -> str:
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_DOCUMENT_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file extension '{ext}'. Allowed: {', '.join(sorted(ALLOWED_DOCUMENT_EXTENSIONS))}"
        )
    return ext

def validate_url_for_ssrf(url: str) -> str:
    """Ensure URL is http/https and does not resolve to private or loopback IP ranges."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise HTTPException(status_code=400, detail="Only HTTP and HTTPS URLs are supported.")

    hostname = parsed.hostname
    if not hostname:
        raise HTTPException(status_code=400, detail="Invalid URL: Missing hostname.")

    # Block localhost and common loopback names
    if hostname.lower() in ("localhost", "127.0.0.1", "::1", "0.0.0.0"):
        raise HTTPException(status_code=400, detail="Access to localhost is restricted for security.")

    try:
        # Resolve hostname to IP to check if it's a private network
        addr_info = socket.getaddrinfo(hostname, None)
        for family, _, _, _, sockaddr in addr_info:
            ip_str = sockaddr[0]
            ip = ipaddress.ip_address(ip_str)
            if ip.is_private or ip.is_loopback or ip.is_reserved or ip.is_link_local:
                raise HTTPException(
                    status_code=400,
                    detail=f"Target URL resolves to private or restricted network address ({ip_str})."
                )
    except socket.gaierror:
        # If DNS fails, we'll let the extractor handle connection error gracefully
        pass

    return url
