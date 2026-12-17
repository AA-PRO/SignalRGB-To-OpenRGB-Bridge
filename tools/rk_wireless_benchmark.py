"""Standalone RK-S98 2.4 GHz RGB pacing test. Exit other keyboard RGB apps first."""
import colorsys
import statistics
import time

rows = [[0, *range(2, 15)], range(19), range(19),
        [*range(13), 14, 15, 16, 17], [*range(12), *range(14, 19)],
        [0, 1, 2, 5, 8, 9, 10, 13, 14, 15, 16, 17]]
groups = [[] for _ in range(10)]
for row, columns in enumerate(rows):
    for col in columns:
        groups[col // 2].append(col * 6 + row)


def frame(t):
    data = bytearray()
    for i, keys in enumerate(groups):
        r, g, b = colorsys.hsv_to_rgb((i / 10 - t * 0.15) % 1, 1, 0.65)
        data.extend([int(g * 255), int(r * 255), int(b * 255), len(keys), *keys])
    chunks = [data[i:i+14] for i in range(0, len(data), 14)]
    for seq, chunk in enumerate(chunks):
        packet = bytearray([0x13, 0x88, len(chunks), seq, 0x10 | len(chunk)])
        packet.extend(chunk)
        packet.extend(bytes(19 - len(packet)))
        packet.append(sum(packet) & 255)
        yield bytes(packet)


def run(kb):
    clock = time.perf_counter
    origin = clock()
    due = origin
    for gap in (20, 17, 14, 12, 10, 8, 6, 5):
        print(f"Testing {gap} ms for 10 seconds", flush=True)
        start = clock()
        frames, writes = [], []
        while clock() - start < 10:
            before = clock()
            for packet in frame(before - origin):
                remaining = due - clock()
                if remaining > 0:
                    time.sleep(remaining)
                sent = clock()
                n = kb.write(packet)
                done = clock()
                if n != 20 or done - sent > 0.25:
                    raise RuntimeError(f"Stopped at {gap} ms: {n} bytes in {done-sent:.3f}s")
                writes.append((done - sent) * 1000)
                due = sent + gap / 1000
            time.sleep(max(0, due - clock()))
            frames.append((clock() - before) * 1000)
        print(f"{gap} ms | {len(frames)/(clock()-start):.2f} sent FPS | "
              f"mean write {statistics.mean(writes):.2f} ms | "
              f"max frame {max(frames):.2f} ms", flush=True)


if __name__ == "__main__":
    import hid
    matches = [d for d in hid.enumerate(0x258A, 0x0150)
               if d["usage_page"] == 0xFF02 and d["usage"] == 2
               and d["interface_number"] == 1 and d["release_number"] == 0x0206]
    if len(matches) != 1:
        raise SystemExit("Expected exactly one matching RK receiver.")
    keyboard = hid.device()
    keyboard.open_path(matches[0]["path"])
    try:
        run(keyboard)
    finally:
        keyboard.close()
