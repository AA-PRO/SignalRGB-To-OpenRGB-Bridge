"""Temporary wired RK-S98 test. Exit SignalRGB before starting and before Ctrl+C."""
import sys, hashlib, threading, secrets, time, statistics, os
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer

MARK = "// RK40 temporary test\n"
SHA = 'b24f3506eb31a3519263abdc0ea5f18efa8b7ee8621080812e5e5ff9b02423f0'
HEADER = bytes.fromhex('09 08 00 00 01 00 7a 01')
TOKEN = secrets.token_hex(24)
URL = '/frame/' + TOKEN + '/'
latest = None
clock = time.perf_counter

JS = """
let inFlight = false;
let lastError = 0;
function deliver(packet) {
    if (inFlight) { return; }
    let hex = "";
    for (let i = 8; i < 386; i++) {
        hex += ("0" + (packet[i] & 255).toString(16)).slice(-2);
    }
    const xhr = new XMLHttpRequest();
    xhr.onreadystatechange = function () {
        if (xhr.readyState !== 4) { return; }
        inFlight = false;
        if (xhr.status !== 200 && Date.now() - lastError > 5000) {
            lastError = Date.now();
            device.log("RK40 helper unavailable: " + xhr.status);
        }
    };
    xhr.open("GET", "http://localhost:6749/frame/TOKEN/" + hex, true);
    inFlight = true;
    xhr.send();
}
"""

def patch(src):
    src = src.replace("setFrameRateTarget(120)", "setFrameRateTarget(60)")
    if hashlib.sha256(src.encode()).hexdigest() != SHA:
        raise ValueError("Unknown RK-S98.js version. Original left unchanged.")
    start = src.index("        const result = device.send_report")
    end = src.index("    } catch (e)", start)
    src = src[:start] + "        deliver(packet);\n" + src[end:]
    # A HID plugin on SignalRGB 2.5.86 cannot access XMLHttpRequest.
    prefix = """
export function Name() { return "RK40 Local Bridge"; }
export function Type() { return "network"; }
export function Version() { return "1.0.0"; }
export function Publisher() { return "AA-PRO"; }
export function Size() { return [80,6]; }
export function DefaultPosition() { return [24,90]; }
export function DefaultScale() { return 3.4; }
export function DiscoveryService() {
    this.Initialize = function () {
        const id = "rk40-local-wired";
        const item = service.getController(id) || { id: id, deviceId: id, name: "RK-S98 40 Hz Test", vendor: "Royal Kludge", ledCount: 98 };
        if (!service.getController(id)) { service.addController(item); }
        service.announceController(item);
    };
    this.Update = function () {};
}
"""
    src = prefix + src[src.index("// Each entry"):]
    src = src.replace("export function Initialize() {", """export function Initialize() {
    device.setName("RK-S98 40 Hz Test");
    device.setSize([80,6]);
    device.setControllableLeds(names,positions);
    device.log("RK40 network mode, XMLHttpRequest: " + typeof XMLHttpRequest);""")
    return MARK + src.replace("let failed = false;", JS.replace("TOKEN", TOKEN)+"\nlet failed = false;").replace("RK-S98 wired:", "RK40 test:")

class Receiver(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass
    def do_GET(self):
        global latest
        if not self.path.startswith(URL) or len(self.path) != len(URL)+756:
            return self.send_error(404)
        try:
            data = bytes.fromhex(self.path[len(URL):])
            if len(data) != 378:
                raise ValueError
        except ValueError:
            return self.send_error(400)
        if latest is None:
            print("First keyboard frame received.",flush=True)
        latest = (clock(), HEADER + data + bytes(134))
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

def stream(kb, rate=40):
    start = due = clock()
    prev = None
    last = None
    gaps, times = [], []
    idle = clock()
    while True:
        if latest is None and clock()-idle > 90:
            print("No frames within 90 seconds. Stopping test.")
            return
        delay = due - clock()
        if delay > 0:
            time.sleep(delay)
        now = clock()
        item = latest
        if item is None or now-item[0] > .1:
            due = now + .01
        else:
            due = now + 1/rate
            if item is not last:
                last = item
                code = kb.send_feature_report(item[1])
                end = clock()
                ms = (end-now)*1000
                if code != 520 or ms > 100:
                    raise RuntimeError(f"Stopped: write returned {code}, took {ms:.1f} ms")
                if prev is not None:
                    gaps.append((end-prev)*1000)
                prev = end
                times.append(ms)
        elapsed = clock()-start
        if elapsed >= 10:
            print(f"{len(times)/elapsed:.2f} writes/s | mean {statistics.mean(times or [0]):.2f} ms | "
                  f"max gap {max(gaps,default=0):.2f} ms | >50ms {sum(g>50 for g in gaps)}",flush=True)
            start = clock()
            gaps.clear()
            times.clear()

def replace(path, data):
    temp = path.with_suffix(".rk40-tmp")
    temp.write_bytes(data)
    os.replace(temp,path)

def restore(path,backup):
    if backup.exists() and path.read_text(encoding="utf-8-sig").startswith(MARK):
        replace(path,backup.read_bytes())
        print("Original keyboard plugin restored. Restart SignalRGB.")
    else:
        print("No active test plugin to restore.")

def main():
    path = Path(sys.argv[1])
    backup = path.with_suffix(".rk40-original")
    if "--restore" in sys.argv:
        return restore(path,backup)
    if path.read_text(encoding="utf-8-sig").startswith(MARK):
        restore(path,backup)
    import hid
    src = path.read_text(encoding="utf-8-sig")
    trial = patch(src).encode()
    devices = [d for d in hid.enumerate(0x258A,0x01AF) if
               (d["interface_number"],d["usage_page"],d["usage"],d["release_number"])==(1,0xff02,2,0x2114)]
    if len(devices)!=1:
        raise RuntimeError("Expected one wired RK S98 revision 2114")
    with HTTPServer(("127.0.0.1",6749),Receiver) as server:
        kb = hid.device()
        kb.open_path(devices[0]["path"])
        try:
            threading.Thread(target=server.serve_forever,daemon=True).start()
            backup.write_bytes(path.read_bytes())
            replace(path,trial)
            print("Ready. Start SignalRGB and apply Rainbow. Exit SignalRGB before Ctrl+C.",flush=True)
            stream(kb)
        except KeyboardInterrupt:
            pass
        finally:
            kb.close()
            if path.read_bytes()==trial:
                restore(path,backup)
if __name__=="__main__":
    main()
