"""Bounded DOCX-to-PDF conversion, preserving the submitted TOC values."""

from pathlib import Path
from urllib.request import Request, build_opener, ProxyHandler
from uuid import uuid4


class GotenbergClient:
    def __init__(self, base_url, timeout=30, max_pdf_bytes=100 * 1024 * 1024):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_pdf_bytes = max_pdf_bytes

    def convert(self, path):
        boundary = uuid4().hex
        fields = {"updateIndexes": "false", "exportBookmarks": "true", "failOnMissingFonts": "true"}
        chunks = []
        for name, value in fields.items():
            chunks.append(
                f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
            )
        chunks.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="files"; filename="work.docx"\r\nContent-Type: application/vnd.openxmlformats-officedocument.wordprocessingml.document\r\n\r\n'.encode()
        )
        chunks.extend([Path(path).read_bytes(), f"\r\n--{boundary}--\r\n".encode()])
        request = Request(
            self.base_url + "/forms/libreoffice/convert",
            data=b"".join(chunks),
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        with build_opener(ProxyHandler({})).open(request, timeout=self.timeout) as response:
            data = response.read(self.max_pdf_bytes + 1)
        if len(data) > self.max_pdf_bytes or not data.startswith(b"%PDF"):
            raise ValueError("Конвертер вернул некорректный или слишком большой PDF.")
        return data
