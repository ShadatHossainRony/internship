"""A TCP proxy that makes a service occasionally slow, for the intermittent-timeout exercise (§19).

python debug/slow-proxy.py LISTEN_PORT TARGET_PORT [DELAY_SECONDS] [SHARE]

Every request that passes through is held back for DELAY_SECONDS with probability SHARE.
"""

import asyncio
import random
import sys
import time

LISTEN, TARGET = int(sys.argv[1]), int(sys.argv[2])
DELAY = float(sys.argv[3]) if len(sys.argv) > 3 else 3.0
SHARE = float(sys.argv[4]) if len(sys.argv) > 4 else 0.3
METHODS = (b"GET ", b"POST ", b"PUT ", b"PATCH ", b"DELETE ", b"HEAD ")


async def pipe(reader, writer, client_side):
    try:
        while data := await reader.read(65536):
            # A chunk that starts with a method is the start of a new request.
            if client_side and data.startswith(METHODS) and random.random() < SHARE:
                print(f"{time.strftime('%H:%M:%S')} delay {DELAY}s {data.split(b' ', 2)[1][:60].decode()}", flush=True)
                await asyncio.sleep(DELAY)
            writer.write(data)
            await writer.drain()
    except ConnectionError:
        pass
    finally:
        writer.close()


async def handle(client_reader, client_writer):
    target_reader, target_writer = await asyncio.open_connection("127.0.0.1", TARGET)
    await asyncio.gather(
        pipe(client_reader, target_writer, True),
        pipe(target_reader, client_writer, False),
    )


async def main():
    server = await asyncio.start_server(handle, "127.0.0.1", LISTEN)
    print(f"127.0.0.1:{LISTEN} -> 127.0.0.1:{TARGET}, {SHARE:.0%} of requests delayed {DELAY}s", flush=True)
    async with server:
        await server.serve_forever()


asyncio.run(main())
