"""Satu-satunya tempat yang berhubungan dengan LLM."""
import logging
import os
import time
from typing import TypeVar

from google import genai
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)
log = logging.getLogger("ai")
BATAS_DETIK = 60  # batas waktu per permintaan


def tanya_llm(masukan: str | list, skema: type[T], percobaan: int = 3) -> T:
    client = genai.Client()  # membaca GEMINI_API_KEY
    for i in range(percobaan):
        mulai = time.monotonic()
        try:
            hasil = client.interactions.create(
                model=os.environ["GEMINI_MODEL"],
                input=masukan,
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": skema.model_json_schema(),
                },
                timeout=BATAS_DETIK,
            )
            jawaban = skema.model_validate_json(hasil.output_text)
            log.info("%s selesai dalam %.1f detik", skema.__name__,
                     time.monotonic() - mulai)
            return jawaban
        except Exception as e:
            log.warning("%s percobaan %d gagal setelah %.1f detik: %s: %s",
                        skema.__name__, i + 1, time.monotonic() - mulai,
                        type(e).__name__, str(e)[:300])
            if i == percobaan - 1:
                raise
            time.sleep(2 ** i)
