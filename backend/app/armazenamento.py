"""Armazenamento: os dados originais ficam separados dos processados.

  dados/brutos/<session_id>.jsonl       cada mensagem exatamente como chegou,
                                         uma por linha (nunca é alterada)
  dados/processados/<session_id>_resumo.json   resumo da sessão (perdas, taxa...)
"""

from __future__ import annotations

import json
import re
from pathlib import Path

_SEGURO = re.compile(r"[^A-Za-z0-9_.-]")


def nome_seguro(session_id: str) -> str:
    """Evita que o session_id vire um caminho (ex.: '../')."""
    return _SEGURO.sub("_", session_id)[:100] or "sem_nome"


class Armazenamento:
    def __init__(self, pasta: Path):
        self.brutos = pasta / "brutos"
        self.processados = pasta / "processados"
        self.brutos.mkdir(parents=True, exist_ok=True)
        self.processados.mkdir(parents=True, exist_ok=True)
        self._abertos: dict[str, object] = {}

    def gravar_bruto(self, session_id: str, texto: str) -> None:
        nome = nome_seguro(session_id)
        f = self._abertos.get(nome)
        if f is None:
            f = open(self.brutos / f"{nome}.jsonl", "a", encoding="utf-8")
            self._abertos[nome] = f
        f.write(texto.replace("\n", " ") + "\n")

    def fechar(self, session_id: str) -> None:
        f = self._abertos.pop(nome_seguro(session_id), None)
        if f is not None:
            f.close()

    def gravar_resumo(self, session_id: str, resumo: dict) -> Path:
        caminho = self.processados / f"{nome_seguro(session_id)}_resumo.json"
        caminho.write_text(json.dumps(resumo, ensure_ascii=False, indent=2), encoding="utf-8")
        return caminho
