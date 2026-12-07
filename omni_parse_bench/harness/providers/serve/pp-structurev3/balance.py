"""Puts several PP-StructureV3 servers behind one port: `python balance.py LISTEN_PORT BACKEND_PORT...`.

Each connection goes to the backend with the fewest open connections, and to the next one when that
backend is down (a server that is restarting), so a restart costs the requests it held, not the run.
Standard library only.
"""
from __future__ import annotations

import asyncio
import sys

HOST = "127.0.0.1"


async def pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        while data := await reader.read(1 << 16):
            writer.write(data)
            await writer.drain()
        if writer.can_write_eof():
            writer.write_eof()
    except (ConnectionError, OSError):
        writer.close()


async def main(listen: int, backends: list[int]) -> None:
    open_now = dict.fromkeys(backends, 0)
    turn = 0

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        nonlocal turn
        turn += 1
        order = sorted(backends, key=lambda p: (open_now[p], (backends.index(p) - turn) % len(backends)))
        for port in order:
            try:
                up_reader, up_writer = await asyncio.open_connection(HOST, port)
            except OSError:
                continue
            open_now[port] += 1
            try:
                await asyncio.gather(pipe(reader, up_writer), pipe(up_reader, writer))
            finally:
                open_now[port] -= 1
                up_writer.close()
                writer.close()
            return
        writer.close()

    server = await asyncio.start_server(handle, "0.0.0.0", listen)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[1]), [int(p) for p in sys.argv[2:]]))
