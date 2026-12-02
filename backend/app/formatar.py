"""Textos que o servidor imprime no terminal.

As velocidades chegam em m/s. Para comparar com a interface do emulador (que
mostra km/h), elas aparecem nas duas unidades: km/h = m/s x 3,6.
"""

from __future__ import annotations

import math
from datetime import datetime

NOMES_OBD = {
    "speed": "vel",
    "rpm": "rot",
    "throttle_position": "borb",
    "engine_load": "carga",
    "coolant_temperature": "temp",
    "accelerator_pedal_position": "pedal",
}


def hora(agora_ms: int) -> str:
    return datetime.fromtimestamp(agora_ms / 1000).strftime("%H:%M:%S.%f")[:-3]


def _n(v, casas: int = 1) -> str:
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return f"{v:.{casas}f}"
    return "?"


def valor_obd(campo: str, v) -> str:
    """Um campo do OBD com a unidade, para leitura humana."""
    if v is None:
        return "—"
    if campo == "speed":
        return f"{_n(v * 3.6 if isinstance(v, (int, float)) else v)} km/h ({_n(v, 2)} m/s)"
    if campo == "rpm":
        return f"{_n(v, 0)} rpm"
    if campo == "coolant_temperature":
        return f"{_n(v, 0)} °C"
    if campo in ("throttle_position", "engine_load", "accelerator_pedal_position"):
        return f"{_n(v)} %"
    return str(v)


def _modulo(vet) -> float | None:
    try:
        return math.sqrt(vet["x"] ** 2 + vet["y"] ** 2 + vet["z"] ** 2)
    except (TypeError, KeyError):
        return None


def linha_pacote(p: dict, agora_ms: int) -> str:
    """Uma linha com tudo o que chegou no pacote."""
    partes = [f"[{hora(agora_ms)}] seq {p.get('sequence')}"]

    obd = p.get("obd")
    if isinstance(obd, dict):
        campos = [f"{NOMES_OBD.get(k, k)} {valor_obd(k, v)}" for k, v in obd.items() if k != "timestamp"]
        partes.append("OBD " + (", ".join(campos) if campos else "(sem campos)"))
    else:
        partes.append("OBD null")

    gps = p.get("gps")
    if isinstance(gps, dict):
        partes.append(
            f"GPS {_n(gps.get('latitude'), 5)}, {_n(gps.get('longitude'), 5)} "
            f"±{_n(gps.get('horizontal_accuracy'))} m, {_n(gps.get('speed'), 2)} m/s"
        )
    else:
        partes.append("GPS null")

    imu = p.get("imu")
    if isinstance(imu, dict):
        a, w = _modulo(imu.get("accelerometer")), _modulo(imu.get("gyroscope"))
        partes.append(f"IMU |a| {_n(a, 2)} m/s², |ω| {_n(w, 3)} rad/s")
    else:
        partes.append("IMU null")
    return " | ".join(partes)


def linha_mudanca(seq, mudou: dict[str, tuple], agora_ms: int) -> str:
    itens = [f"{NOMES_OBD.get(k, k)} {valor_obd(k, a)} → {valor_obd(k, d)}" for k, (a, d) in mudou.items()]
    return f"[{hora(agora_ms)}] seq {seq} OBD mudou: " + "; ".join(itens)


def linha_resumo(r: dict) -> str:
    disp = r["disponibilidade_pct"]
    idade = r["idade_mediana_ms"]

    def ms(v):
        return "—" if v is None else f"{v:.0f} ms"

    return (
        f"=== {r['session_id']} | {r['duracao_s']:.1f} s | {r['pacotes']} pacotes ({r['taxa_hz']:.1f} Hz) | "
        f"perdidos {r['perdidos']} | fora de ordem {r['fora_de_ordem']} | inválidos {r['invalidos']}\n"
        f"    disponível: GPS {disp['gps']:.0f}%  IMU {disp['imu']:.0f}%  OBD {disp['obd']:.0f}% | "
        f"OBD atualiza a {r['taxa_obd_hz']:.1f} Hz | "
        f"idade mediana: OBD {ms(idade['obd'])}, GPS {ms(idade['gps'])}, IMU {ms(idade['imu'])} "
        f"(inclui a diferença de relógio celular x PC)"
    )


def linha_total(r: dict) -> str:
    lac = ", ".join(f"{a}–{b}" if a != b else f"{a}" for a, b in r["lacunas_recentes"]) or "nenhuma"
    return (
        f"### fim da conexão {r['session_id']} (veículo {r['vehicle_id']}) | conexões {r['conexoes']} | "
        f"{r['pacotes']} pacotes em {r['duracao_s']:.1f} s ({r['taxa_media_hz']:.1f} Hz) | "
        f"último seq {r['ultimo_sequence']} | perdidos {r['perdidos']} | fora de ordem {r['fora_de_ordem']} | "
        f"inválidos {r['invalidos']}\n"
        f"    campos do OBD recebidos: {', '.join(r['campos_obd']) or 'nenhum'} | lacunas recentes: {lac}"
    )
