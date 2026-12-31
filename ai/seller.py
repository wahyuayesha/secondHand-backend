"""Alur penjual: analisis deskripsi, lalu draft listing."""
from ai import prompts
from ai.client import tanya_llm
from ai.schemas import AnalisisInput, AnalisisOutput, DraftInput, DraftOutput


def analisis(data: AnalisisInput) -> AnalisisOutput:
    prompt = prompts.ANALISIS.format(data=data.model_dump_json())
    return tanya_llm(prompt, AnalisisOutput)


def buat_draft(data: DraftInput) -> DraftOutput:
    prompt = prompts.DRAFT.format(data=data.model_dump_json())
    return tanya_llm(prompt, DraftOutput)
