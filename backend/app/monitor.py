"""Monitoramento de cada sessão: sequência, perdas, taxa, idade dos dados e
disponibilidade dos sensores (seção 4.2 da especificação).

Lógica pura, sem FastAPI, para ser testada com pytest.

Sobre a "idade" de cada leitura: é o horário em que o pacote chegou ao PC menos
o timestamp de aquisição gravado pelo celular. Como os dois relógios não são o
mesmo, o valor inclui a diferença entre eles e serve para comparar fontes e ver
tendências, não como medida absoluta do atraso. A latência de ida e volta
medida pelo app (pelo ack) não tem esse problema.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from .ingestao import BLOCOS


@dataclass
class Registro:
    """O que o monitor concluiu sobre um pacote."""

    sequence: int | None
    perdidos_antes: int = 0  # pacotes que faltaram entre o anterior e este
    fora_de_ordem: bool = False  # sequence menor ou igual ao último já visto
    obd_mudou: dict[str, tuple] = field(default_factory=dict)  # campo -> (antes, depois)
    obd_novo: bool = False  # o OBD trouxe uma leitura nova (timestamp mudou)


@dataclass
class Janela:
    """Contadores de um intervalo, zerados a cada resumo."""

    inicio_ms: int
    pacotes: int = 0
    perdidos: int = 0
    fora_de_ordem: int = 0
    invalidos: int = 0
    com_bloco: dict[str, int] = field(default_factory=lambda: {b: 0 for b in BLOCOS})
    leituras_obd: int = 0
    idades: dict[str, list[int]] = field(default_factory=lambda: {b: [] for b in BLOCOS})


class MonitorSessao:
    def __init__(self, session_id: str, agora_ms: int):
        self.session_id = session_id
        self.inicio_ms = agora_ms
        self.conexoes = 0
        self.total = 0
        self.perdidos = 0
        self.fora_de_ordem = 0
        self.invalidos = 0
        self.ultimo_seq: int | None = None
        self.vehicle_id: str | None = None
        self.campos_obd: set[str] = set()
        self._obd_anterior: dict | None = None
        self._ts_obd_anterior: int | None = None
        self._lacunas: deque[tuple[int, int]] = deque(maxlen=20)  # (de, até) perdidos
        self.janela = Janela(agora_ms)

    # ------------------------------------------------------------------
    def registrar(self, p: dict, valido: bool, agora_ms: int) -> Registro:
        seq = p.get("sequence") if isinstance(p, dict) else None
        reg = Registro(sequence=seq if isinstance(seq, int) else None)
        self.total += 1
        self.janela.pacotes += 1
        if not valido:
            self.invalidos += 1
            self.janela.invalidos += 1
        if not isinstance(p, dict):
            return reg
        if isinstance(p.get("vehicle_id"), str):
            self.vehicle_id = p["vehicle_id"]

        # sequência
        if reg.sequence is not None:
            if self.ultimo_seq is None:
                self.ultimo_seq = reg.sequence
            elif reg.sequence > self.ultimo_seq:
                faltaram = reg.sequence - self.ultimo_seq - 1
                if faltaram:
                    reg.perdidos_antes = faltaram
                    self.perdidos += faltaram
                    self.janela.perdidos += faltaram
                    self._lacunas.append((self.ultimo_seq + 1, reg.sequence - 1))
                self.ultimo_seq = reg.sequence
            else:
                reg.fora_de_ordem = True
                self.fora_de_ordem += 1
                self.janela.fora_de_ordem += 1

        # disponibilidade e idade de cada fonte
        for b in BLOCOS:
            bloco = p.get(b)
            if isinstance(bloco, dict):
                self.janela.com_bloco[b] += 1
                ts = bloco.get("timestamp")
                if isinstance(ts, int) and not isinstance(ts, bool):
                    self.janela.idades[b].append(agora_ms - ts)

        # OBD: leitura nova e campos que mudaram
        obd = p.get("obd")
        if isinstance(obd, dict):
            ts = obd.get("timestamp")
            if ts != self._ts_obd_anterior:
                reg.obd_novo = True
                self.janela.leituras_obd += 1
                self._ts_obd_anterior = ts
            valores = {k: v for k, v in obd.items() if k != "timestamp"}
            self.campos_obd.update(valores)
            if self._obd_anterior is not None:
                for k in sorted(set(valores) | set(self._obd_anterior)):
                    antes, depois = self._obd_anterior.get(k), valores.get(k)
                    if antes != depois:
                        reg.obd_mudou[k] = (antes, depois)
            self._obd_anterior = valores
        return reg

    # ------------------------------------------------------------------
    def fechar_janela(self, agora_ms: int) -> dict:
        """Resumo do intervalo desde o último resumo, e começa outro."""
        j = self.janela
        dur_s = max((agora_ms - j.inicio_ms) / 1000, 1e-9)

        def mediana(xs: list[int]) -> float | None:
            if not xs:
                return None
            s = sorted(xs)
            n = len(s)
            return float(s[n // 2]) if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2

        resumo = {
            "session_id": self.session_id,
            "duracao_s": dur_s,
            "pacotes": j.pacotes,
            "taxa_hz": j.pacotes / dur_s,
            "perdidos": j.perdidos,
            "fora_de_ordem": j.fora_de_ordem,
            "invalidos": j.invalidos,
            "disponibilidade_pct": {
                b: (100 * j.com_bloco[b] / j.pacotes if j.pacotes else 0.0) for b in BLOCOS
            },
            "taxa_obd_hz": j.leituras_obd / dur_s,
            "idade_mediana_ms": {b: mediana(j.idades[b]) for b in BLOCOS},
        }
        self.janela = Janela(agora_ms)
        return resumo

    def resumo_total(self, agora_ms: int) -> dict:
        dur_s = max((agora_ms - self.inicio_ms) / 1000, 1e-9)
        return {
            "session_id": self.session_id,
            "vehicle_id": self.vehicle_id,
            "conexoes": self.conexoes,
            "duracao_s": dur_s,
            "pacotes": self.total,
            "taxa_media_hz": self.total / dur_s,
            "ultimo_sequence": self.ultimo_seq,
            "perdidos": self.perdidos,
            "fora_de_ordem": self.fora_de_ordem,
            "invalidos": self.invalidos,
            "campos_obd": sorted(self.campos_obd),
            "lacunas_recentes": list(self._lacunas),
        }
