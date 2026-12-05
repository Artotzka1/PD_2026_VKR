"""Bounded validation for uploaded DOCX documents and template samples."""

from io import BytesIO
from zipfile import ZipFile, BadZipFile
from fastapi import HTTPException
from app.core.config import settings


async def read_docx_upload(file):
    if not file.filename or not file.filename.casefold().endswith(".docx"):
        raise HTTPException(422, "Загрузите файл DOCX.")
    chunks = []
    size = 0
    try:
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > settings.MAX_FILE_SIZE_MB * 1024 * 1024:
                raise HTTPException(413, "Превышен допустимый размер DOCX.")
            chunks.append(chunk)
        content = b"".join(chunks)
        with ZipFile(BytesIO(content)) as archive:
            if not {"[Content_Types].xml", "word/document.xml"} <= set(archive.namelist()):
                raise ValueError("Missing DOCX parts")
            if sum(item.file_size for item in archive.infolist()) > 200 * 1024 * 1024:
                raise HTTPException(413, "Слишком большой распакованный DOCX.")
            if any(item.flag_bits & 1 for item in archive.infolist()):
                raise HTTPException(422, "Зашифрованный DOCX не поддерживается.")
    except (BadZipFile, ValueError) as exc:
        raise HTTPException(422, "Файл не является корректным DOCX.") from exc
    finally:
        await file.close()
    return content
