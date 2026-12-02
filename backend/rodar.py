"""Inicia o servidor e mostra o endereço para colocar no app.

    python rodar.py                 # porta 8000, linha completa a cada 25 pacotes
    python rodar.py --cada 1        # imprime todos os pacotes
    python rodar.py --resumo 2      # resumo a cada 2 s
"""

from __future__ import annotations

import argparse
import os
import socket


def ip_local() -> str:
    """IP do PC na rede local (não envia nada: só escolhe a interface)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def main() -> None:
    ap = argparse.ArgumentParser(description="Backend de teste do Fuel Sentinel")
    ap.add_argument("--porta", type=int, default=8000)
    ap.add_argument("--cada", type=int, default=25, help="imprime a linha completa a cada N pacotes")
    ap.add_argument("--resumo", type=float, default=5, help="intervalo do resumo, em segundos")
    args = ap.parse_args()

    os.environ["FS_IMPRIMIR_CADA"] = str(args.cada)
    os.environ["FS_RESUMO_S"] = str(args.resumo)

    print("=" * 70)
    print(" Fuel Sentinel - backend de teste")
    print(f" No app, em 'Servidor', use:  ws://{ip_local()}:{args.porta}")
    print(f" Status no navegador:         http://{ip_local()}:{args.porta}/")
    print(" Celular e PC precisam estar na mesma rede Wi-Fi. Ctrl+C para parar.")
    print("=" * 70, flush=True)

    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=args.porta, log_level="warning")


if __name__ == "__main__":
    main()
