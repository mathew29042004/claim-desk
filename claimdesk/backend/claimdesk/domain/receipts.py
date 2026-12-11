import hashlib

from claimdesk.domain.exceptions import InvalidReceiptError
from claimdesk.domain.models import Receipt

MAX_SIZE = 5 * 1024 * 1024

# the first bytes of each file type we allow
FILE_STARTS = {
    b"%PDF-": "application/pdf",
    b"\x89PNG\r\n\x1a\n": "image/png",
    b"\xff\xd8\xff": "image/jpeg",
}


def file_type(data: bytes) -> str | None:
    # we look at the bytes, not the file name, because the name can lie
    for start, content_type in FILE_STARTS.items():
        if data.startswith(start):
            return content_type
    return None


def clean_name(file_name: str) -> str:
    # keep only the last part, so "../../x.pdf" becomes "x.pdf"
    name = file_name.replace("\\", "/").split("/")[-1].strip()
    return name[:100] or "receipt"


def make_receipt(file_name: str, data: bytes) -> Receipt:
    if not data:
        raise InvalidReceiptError("the file is empty")
    if len(data) > MAX_SIZE:
        raise InvalidReceiptError("the file is bigger than 5 MB")
    content_type = file_type(data)
    if content_type is None:
        raise InvalidReceiptError("only PDF, PNG and JPEG receipts are allowed")
    return Receipt(
        file_name=clean_name(file_name),
        content_type=content_type,
        size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
    )
