"""Ingestão: confere se cada pacote do app segue a seção 4.1 da especificação.

Separa dois níveis:
  * erros: o pacote não tem a estrutura esperada (campo faltando, tipo errado)
  * avisos: a estrutura está certa, mas um valor está fora da faixa possível

As faixas do OBD são as dos PIDs do modo 01 da SAE J1979 (o que o PID consegue
representar), não limites de um carro específico. As unidades são as que o app
envia: velocidades em m/s, aceleração em m/s², rotação angular em rad/s,
timestamps em milissegundos desde 01/01/1970 (UTC).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

# Timestamps aceitos: de 2020 até um dia depois do horário do servidor.
TS_MIN_MS = 1_577_836_800_000  # 01/01/2020 00:00 UTC
UM_DIA_MS = 86_400_000

# Faixas dos campos do OBD (SAE J1979, modo 01), já nas unidades do app.
FAIXAS_OBD: dict[str, tuple[float, float, str]] = {
    "speed": (0.0, 255 / 3.6, "m/s"),  # PID 0D: 0 a 255 km/h
    "rpm": (0.0, 16383.75, "rpm"),  # PID 0C
    "throttle_position": (0.0, 100.0, "%"),  # PID 11
    "engine_load": (0.0, 100.0, "%"),  # PID 04
    "coolant_temperature": (-40.0, 215.0, "°C"),  # PID 05
    "accelerator_pedal_position": (0.0, 100.0, "%"),  # PID 49
}

BLOCOS = ("gps", "imu", "obd")


@dataclass
class Resultado:
    erros: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    @property
    def valido(self) -> bool:
        return not self.erros


def _numero(v) -> bool:
    """Número de verdade (bool não conta) e finito."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _inteiro(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _timestamp(bloco: str, ts, agora_ms: int, r: Resultado) -> None:
    if ts is None:
        r.erros.append(f"{bloco}.timestamp ausente")
    elif not _inteiro(ts):
        r.erros.append(f"{bloco}.timestamp deveria ser inteiro (ms), veio {ts!r}")
    elif ts < TS_MIN_MS or ts > agora_ms + UM_DIA_MS:
        r.avisos.append(f"{bloco}.timestamp fora do esperado ({ts}): confira o relógio do celular")


def _faixa(nome: str, v, minimo: float, maximo: float, unidade: str, r: Resultado) -> None:
    if not _numero(v):
        r.erros.append(f"{nome} deveria ser número, veio {v!r}")
    elif not (minimo <= v <= maximo):
        r.avisos.append(f"{nome} = {v} {unidade} fora da faixa [{minimo:g}, {maximo:g}]")


def _gps(g: dict, agora_ms: int, r: Resultado) -> None:
    _timestamp("gps", g.get("timestamp"), agora_ms, r)
    for campo in ("latitude", "longitude"):
        if campo not in g:
            r.erros.append(f"gps.{campo} ausente")
    if "latitude" in g:
        _faixa("gps.latitude", g["latitude"], -90, 90, "°", r)
    if "longitude" in g:
        _faixa("gps.longitude", g["longitude"], -180, 180, "°", r)
    opcionais = {
        "speed": (0, 120, "m/s"),
        "heading": (0, 360, "°"),
        "horizontal_accuracy": (0, 10_000, "m"),
        "speed_accuracy": (0, 1_000, "m/s"),
    }
    for campo, (lo, hi, un) in opcionais.items():
        if campo in g and g[campo] is not None:
            _faixa(f"gps.{campo}", g[campo], lo, hi, un, r)


def _vetor(nome: str, v, r: Resultado) -> None:
    if not isinstance(v, dict):
        r.erros.append(f"{nome} deveria ser objeto com x, y, z")
        return
    for eixo in ("x", "y", "z"):
        if not _numero(v.get(eixo)):
            r.erros.append(f"{nome}.{eixo} deveria ser número, veio {v.get(eixo)!r}")


def _imu(i: dict, agora_ms: int, r: Resultado) -> None:
    _timestamp("imu", i.get("timestamp"), agora_ms, r)
    _vetor("imu.accelerometer", i.get("accelerometer"), r)
    _vetor("imu.gyroscope", i.get("gyroscope"), r)


def _obd(o: dict, agora_ms: int, r: Resultado) -> None:
    _timestamp("obd", o.get("timestamp"), agora_ms, r)
    for campo, valor in o.items():
        if campo == "timestamp":
            continue
        if campo in FAIXAS_OBD:
            lo, hi, un = FAIXAS_OBD[campo]
            _faixa(f"obd.{campo}", valor, lo, hi, un, r)
        else:
            r.avisos.append(f"obd.{campo} não está na lista de campos conhecidos")


def validar(p, session_id_url: str | None = None, agora_ms: int = 0) -> Resultado:
    """Confere um pacote já convertido de JSON para dict."""
    r = Resultado()
    if not isinstance(p, dict):
        r.erros.append("o pacote deveria ser um objeto JSON")
        return r

    for campo in ("session_id", "vehicle_id"):
        if not isinstance(p.get(campo), str) or not p.get(campo):
            r.erros.append(f"{campo} ausente ou vazio")
    seq = p.get("sequence")
    if not _inteiro(seq) or seq < 1:
        r.erros.append(f"sequence deveria ser inteiro >= 1, veio {seq!r}")

    if session_id_url and isinstance(p.get("session_id"), str) and p["session_id"] != session_id_url:
        r.avisos.append(f"session_id do pacote ({p['session_id']}) difere do endereço ({session_id_url})")

    for bloco in BLOCOS:
        if bloco not in p:
            r.erros.append(f"bloco {bloco} ausente (sem leitura deve vir null)")
            continue
        valor = p[bloco]
        if valor is None:
            continue
        if not isinstance(valor, dict):
            r.erros.append(f"bloco {bloco} deveria ser objeto ou null")
            continue
        {"gps": _gps, "imu": _imu, "obd": _obd}[bloco](valor, agora_ms, r)
    return r
