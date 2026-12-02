"""Cliente que imita o app, para testar o servidor sem celular.

    python cliente_simulado.py                       # 50 Hz por 10 s em localhost
    python cliente_simulado.py --servidor ws://192.168.0.10:8000 --hz 50 --segundos 30
    python cliente_simulado.py --perder 100          # pula o seq 100 (testa a detecção de perdas)

Os valores são inventados só para exercitar o servidor (não são dados reais).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import time

import websockets


def pacote(seq: int, t_ms: int, session_id: str) -> dict:
    s = seq / 50
    vel_kmh = 40 + 20 * math.sin(s / 5)
    obd_ts = t_ms - (t_ms % 200)  # OBD muda a cada 200 ms, como um ELM327 lendo vários PIDs
    return {
        "session_id": session_id,
        "vehicle_id": "SIMULADO",
        "sequence": seq,
        "gps": {"timestamp": t_ms - 300, "latitude": -22.5891 + s * 1e-5, "longitude": -43.2843,
                "altitude": 24.0, "speed": vel_kmh / 3.6, "heading": 90.0,
                "horizontal_accuracy": 3.0, "speed_accuracy": 0.5},
        "imu": {"timestamp": t_ms - 5, "accelerometer": {"x": 0.1, "y": 0.2, "z": 9.81},
                "gyroscope": {"x": 0.0, "y": 0.0, "z": 0.01}},
        "obd": {"timestamp": obd_ts, "speed": round(vel_kmh) / 3.6, "rpm": round(800 + vel_kmh * 40),
                "throttle_position": 20.0, "engine_load": 30.0, "coolant_temperature": 88,
                "accelerator_pedal_position": 15.0},
    }


async def rodar(servidor: str, hz: float, segundos: float, perder: set[int]) -> None:
    session_id = time.strftime("simulado_%Y%m%d_%H%M%S")
    uri = f"{servidor.rstrip('/')}/ws/vehicle/{session_id}"
    print("conectando em", uri)
    acks, lat = 0, []
    enviado_em: dict[int, float] = {}
    async with websockets.connect(uri) as ws:

        async def ouvir():
            nonlocal acks
            async for m in ws:
                d = json.loads(m)
                if d.get("type") == "ack":
                    acks += 1
                    t0 = enviado_em.pop(d["sequence"], None)
                    if t0 is not None:
                        lat.append((time.perf_counter() - t0) * 1000)

        ouvinte = asyncio.create_task(ouvir())
        n = int(hz * segundos)
        for seq in range(1, n + 1):
            if seq not in perder:
                enviado_em[seq] = time.perf_counter()
                await ws.send(json.dumps(pacote(seq, time.time_ns() // 1_000_000, session_id)))
            await asyncio.sleep(1 / hz)
        await asyncio.sleep(0.5)
        ouvinte.cancel()
    lat.sort()
    med = lat[len(lat) // 2] if lat else float("nan")
    print(f"enviados {n - len(perder)} | acks {acks} | latência mediana {med:.1f} ms")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--servidor", default="ws://127.0.0.1:8000")
    ap.add_argument("--hz", type=float, default=50)
    ap.add_argument("--segundos", type=float, default=10)
    ap.add_argument("--perder", type=int, nargs="*", default=[])
    a = ap.parse_args()
    asyncio.run(rodar(a.servidor, a.hz, a.segundos, set(a.perder)))


if __name__ == "__main__":
    main()
