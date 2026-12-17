"""RK-S98 wired bridge. Install with --install PATH_TO_NATIVE_JS, undo with --remove."""
import logging, logging.handlers, json, socket
import sys, hashlib, threading, secrets, time, os
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer

MARK = "// RK40 permanent bridge\n"
SHA = 'b24f3506eb31a3519263abdc0ea5f18efa8b7ee8621080812e5e5ff9b02423f0'
HEADER = bytes.fromhex('09 08 00 00 01 00 7a 01')
TOKEN = secrets.token_hex(24)
URL = '/frame/' + TOKEN + '/'
latest = None
clock = time.perf_counter

JS = """
let pending = null; let sent = 0;
let lastError = 0;
function deliver(packet) {
    if (pending && Date.now() - sent < 1500) { return; }
    let hex = "";
    for (let i = 8; i < 386; i++) {
        hex += ("0" + (packet[i] & 255).toString(16)).slice(-2);
    }
    const xhr = new XMLHttpRequest();
    xhr.onreadystatechange = function () {
        if (xhr.readyState !== 4) { return; }
        if (pending !== xhr) { return; } pending = null;
        if (xhr.status !== 200 && Date.now() - lastError > 5000) {
            lastError = Date.now();
            device.log("RK40 helper unavailable: " + xhr.status);
        }
    };
    xhr.open("GET", "http://localhost:6749/frame/TOKEN/" + hex, true);
    pending = xhr; sent = Date.now();
    try { xhr.send(); } catch (e) { pending = null; }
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
        const item = service.getController(id) || { id: id, deviceId: id, name: "Royal Kludge RK-S98 RGB (40 Hz)", vendor: "Royal Kludge", ledCount: 98 };
        if (!service.getController(id)) { service.addController(item); }
        service.announceController(item);
    };
    this.Update = function () {};
}
"""
    src = prefix + src[src.index("// Each entry"):]
    src = src.replace("export function Initialize() {", """export function Initialize() {
    device.setName("Royal Kludge RK-S98 RGB (40 Hz)");
    try { device.setImageFromUrl("data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSIyNDAiIGhlaWdodD0iMjQwIj48cmVjdCB4PSI0IiB5PSI3MyIgd2lkdGg9IjIzMiIgaGVpZ2h0PSI5NCIgcng9IjkiIGZpbGw9IiNlZmU1ZDAiLz48cmVjdCB4PSIxODYiIHk9Ijc4IiB3aWR0aD0iMjkiIGhlaWdodD0iMTIiIHJ4PSIzIiBmaWxsPSIjMTkyODM0Ii8+PGNpcmNsZSBjeD0iMjI1IiBjeT0iODQiIHI9IjYiIGZpbGw9IiM0MzQzNGIiLz48cmVjdCB4PSIxMCIgeT0iNzkiIHdpZHRoPSI5IiBoZWlnaHQ9IjExIiByeD0iMiIgZmlsbD0iI2Q2NzA0MyIvPjxyZWN0IHg9IjIxIiB5PSI3OSIgd2lkdGg9IjkiIGhlaWdodD0iMTEiIHJ4PSIyIiBmaWxsPSIjMzk0MDRhIi8+PHJlY3QgeD0iMzIiIHk9Ijc5IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSI0MyIgeT0iNzkiIHdpZHRoPSI5IiBoZWlnaHQ9IjExIiByeD0iMiIgZmlsbD0iIzM5NDA0YSIvPjxyZWN0IHg9IjU0IiB5PSI3OSIgd2lkdGg9IjkiIGhlaWdodD0iMTEiIHJ4PSIyIiBmaWxsPSIjMzk0MDRhIi8+PHJlY3QgeD0iNjUiIHk9Ijc5IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSI3NiIgeT0iNzkiIHdpZHRoPSI5IiBoZWlnaHQ9IjExIiByeD0iMiIgZmlsbD0iIzM5NDA0YSIvPjxyZWN0IHg9Ijg3IiB5PSI3OSIgd2lkdGg9IjkiIGhlaWdodD0iMTEiIHJ4PSIyIiBmaWxsPSIjMzk0MDRhIi8+PHJlY3QgeD0iOTgiIHk9Ijc5IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSIxMDkiIHk9Ijc5IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSIxMjAiIHk9Ijc5IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSIxMzEiIHk9Ijc5IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSIxNDIiIHk9Ijc5IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSIxNTMiIHk9Ijc5IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSIxNjQiIHk9Ijc5IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSIxMCIgeT0iOTMiIHdpZHRoPSI5IiBoZWlnaHQ9IjExIiByeD0iMiIgZmlsbD0iIzM5NDA0YSIvPjxyZWN0IHg9IjIxIiB5PSI5MyIgd2lkdGg9IjkiIGhlaWdodD0iMTEiIHJ4PSIyIiBmaWxsPSIjMzk0MDRhIi8+PHJlY3QgeD0iMzIiIHk9IjkzIiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSI0MyIgeT0iOTMiIHdpZHRoPSI5IiBoZWlnaHQ9IjExIiByeD0iMiIgZmlsbD0iIzM5NDA0YSIvPjxyZWN0IHg9IjU0IiB5PSI5MyIgd2lkdGg9IjkiIGhlaWdodD0iMTEiIHJ4PSIyIiBmaWxsPSIjMzk0MDRhIi8+PHJlY3QgeD0iNjUiIHk9IjkzIiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSI3NiIgeT0iOTMiIHdpZHRoPSI5IiBoZWlnaHQ9IjExIiByeD0iMiIgZmlsbD0iIzM5NDA0YSIvPjxyZWN0IHg9Ijg3IiB5PSI5MyIgd2lkdGg9IjkiIGhlaWdodD0iMTEiIHJ4PSIyIiBmaWxsPSIjMzk0MDRhIi8+PHJlY3QgeD0iOTgiIHk9IjkzIiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSIxMDkiIHk9IjkzIiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSIxMjAiIHk9IjkzIiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSIxMzEiIHk9IjkzIiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSIxNDIiIHk9IjkzIiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSIxNTMiIHk9IjkzIiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSIxNjQiIHk9IjkzIiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSIxNzUiIHk9IjkzIiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiNhOWM1Y2UiLz48cmVjdCB4PSIxODYiIHk9IjkzIiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiNhOWM1Y2UiLz48cmVjdCB4PSIxOTciIHk9IjkzIiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiNhOWM1Y2UiLz48cmVjdCB4PSIyMDgiIHk9IjkzIiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiNhOWM1Y2UiLz48cmVjdCB4PSIyMTkiIHk9IjkzIiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiNhOWM1Y2UiLz48cmVjdCB4PSIxMCIgeT0iMTA3IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSIyMSIgeT0iMTA3IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSIzMiIgeT0iMTA3IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSI0MyIgeT0iMTA3IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSI1NCIgeT0iMTA3IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSI2NSIgeT0iMTA3IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSI3NiIgeT0iMTA3IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSI4NyIgeT0iMTA3IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSI5OCIgeT0iMTA3IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSIxMDkiIHk9IjEwNyIgd2lkdGg9IjkiIGhlaWdodD0iMTEiIHJ4PSIyIiBmaWxsPSIjMzk0MDRhIi8+PHJlY3QgeD0iMTIwIiB5PSIxMDciIHdpZHRoPSI5IiBoZWlnaHQ9IjExIiByeD0iMiIgZmlsbD0iIzM5NDA0YSIvPjxyZWN0IHg9IjEzMSIgeT0iMTA3IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSIxNDIiIHk9IjEwNyIgd2lkdGg9IjkiIGhlaWdodD0iMTEiIHJ4PSIyIiBmaWxsPSIjMzk0MDRhIi8+PHJlY3QgeD0iMTUzIiB5PSIxMDciIHdpZHRoPSI5IiBoZWlnaHQ9IjExIiByeD0iMiIgZmlsbD0iIzM5NDA0YSIvPjxyZWN0IHg9IjE2NCIgeT0iMTA3IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSIxNzUiIHk9IjEwNyIgd2lkdGg9IjkiIGhlaWdodD0iMTEiIHJ4PSIyIiBmaWxsPSIjYTljNWNlIi8+PHJlY3QgeD0iMTg2IiB5PSIxMDciIHdpZHRoPSI5IiBoZWlnaHQ9IjExIiByeD0iMiIgZmlsbD0iI2E5YzVjZSIvPjxyZWN0IHg9IjE5NyIgeT0iMTA3IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiNhOWM1Y2UiLz48cmVjdCB4PSIyMDgiIHk9IjEwNyIgd2lkdGg9IjkiIGhlaWdodD0iMTEiIHJ4PSIyIiBmaWxsPSIjYTljNWNlIi8+PHJlY3QgeD0iMjE5IiB5PSIxMDciIHdpZHRoPSI5IiBoZWlnaHQ9IjExIiByeD0iMiIgZmlsbD0iI2E5YzVjZSIvPjxyZWN0IHg9IjEwIiB5PSIxMjEiIHdpZHRoPSI5IiBoZWlnaHQ9IjExIiByeD0iMiIgZmlsbD0iIzM5NDA0YSIvPjxyZWN0IHg9IjIxIiB5PSIxMjEiIHdpZHRoPSI5IiBoZWlnaHQ9IjExIiByeD0iMiIgZmlsbD0iIzM5NDA0YSIvPjxyZWN0IHg9IjMyIiB5PSIxMjEiIHdpZHRoPSI5IiBoZWlnaHQ9IjExIiByeD0iMiIgZmlsbD0iIzM5NDA0YSIvPjxyZWN0IHg9IjQzIiB5PSIxMjEiIHdpZHRoPSI5IiBoZWlnaHQ9IjExIiByeD0iMiIgZmlsbD0iIzM5NDA0YSIvPjxyZWN0IHg9IjU0IiB5PSIxMjEiIHdpZHRoPSI5IiBoZWlnaHQ9IjExIiByeD0iMiIgZmlsbD0iIzM5NDA0YSIvPjxyZWN0IHg9IjY1IiB5PSIxMjEiIHdpZHRoPSI5IiBoZWlnaHQ9IjExIiByeD0iMiIgZmlsbD0iIzM5NDA0YSIvPjxyZWN0IHg9Ijc2IiB5PSIxMjEiIHdpZHRoPSI5IiBoZWlnaHQ9IjExIiByeD0iMiIgZmlsbD0iIzM5NDA0YSIvPjxyZWN0IHg9Ijg3IiB5PSIxMjEiIHdpZHRoPSI5IiBoZWlnaHQ9IjExIiByeD0iMiIgZmlsbD0iIzM5NDA0YSIvPjxyZWN0IHg9Ijk4IiB5PSIxMjEiIHdpZHRoPSI5IiBoZWlnaHQ9IjExIiByeD0iMiIgZmlsbD0iIzM5NDA0YSIvPjxyZWN0IHg9IjEwOSIgeT0iMTIxIiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSIxMjAiIHk9IjEyMSIgd2lkdGg9IjkiIGhlaWdodD0iMTEiIHJ4PSIyIiBmaWxsPSIjMzk0MDRhIi8+PHJlY3QgeD0iMTMxIiB5PSIxMjEiIHdpZHRoPSI5IiBoZWlnaHQ9IjExIiByeD0iMiIgZmlsbD0iIzM5NDA0YSIvPjxyZWN0IHg9IjE0MiIgeT0iMTIxIiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSIxNTMiIHk9IjEyMSIgd2lkdGg9IjkiIGhlaWdodD0iMTEiIHJ4PSIyIiBmaWxsPSIjMzk0MDRhIi8+PHJlY3QgeD0iMTY0IiB5PSIxMjEiIHdpZHRoPSI5IiBoZWlnaHQ9IjExIiByeD0iMiIgZmlsbD0iIzM5NDA0YSIvPjxyZWN0IHg9IjE3NSIgeT0iMTIxIiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiNhOWM1Y2UiLz48cmVjdCB4PSIxODYiIHk9IjEyMSIgd2lkdGg9IjkiIGhlaWdodD0iMTEiIHJ4PSIyIiBmaWxsPSIjYTljNWNlIi8+PHJlY3QgeD0iMTk3IiB5PSIxMjEiIHdpZHRoPSI5IiBoZWlnaHQ9IjExIiByeD0iMiIgZmlsbD0iI2E5YzVjZSIvPjxyZWN0IHg9IjIwOCIgeT0iMTIxIiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiNhOWM1Y2UiLz48cmVjdCB4PSIyMTkiIHk9IjEyMSIgd2lkdGg9IjkiIGhlaWdodD0iMTEiIHJ4PSIyIiBmaWxsPSIjYTljNWNlIi8+PHJlY3QgeD0iMTAiIHk9IjEzNSIgd2lkdGg9IjkiIGhlaWdodD0iMTEiIHJ4PSIyIiBmaWxsPSIjMzk0MDRhIi8+PHJlY3QgeD0iMjEiIHk9IjEzNSIgd2lkdGg9IjkiIGhlaWdodD0iMTEiIHJ4PSIyIiBmaWxsPSIjMzk0MDRhIi8+PHJlY3QgeD0iMzIiIHk9IjEzNSIgd2lkdGg9IjkiIGhlaWdodD0iMTEiIHJ4PSIyIiBmaWxsPSIjMzk0MDRhIi8+PHJlY3QgeD0iNDMiIHk9IjEzNSIgd2lkdGg9IjkiIGhlaWdodD0iMTEiIHJ4PSIyIiBmaWxsPSIjMzk0MDRhIi8+PHJlY3QgeD0iNTQiIHk9IjEzNSIgd2lkdGg9IjkiIGhlaWdodD0iMTEiIHJ4PSIyIiBmaWxsPSIjMzk0MDRhIi8+PHJlY3QgeD0iNjUiIHk9IjEzNSIgd2lkdGg9IjkiIGhlaWdodD0iMTEiIHJ4PSIyIiBmaWxsPSIjMzk0MDRhIi8+PHJlY3QgeD0iNzYiIHk9IjEzNSIgd2lkdGg9IjkiIGhlaWdodD0iMTEiIHJ4PSIyIiBmaWxsPSIjMzk0MDRhIi8+PHJlY3QgeD0iODciIHk9IjEzNSIgd2lkdGg9IjkiIGhlaWdodD0iMTEiIHJ4PSIyIiBmaWxsPSIjMzk0MDRhIi8+PHJlY3QgeD0iOTgiIHk9IjEzNSIgd2lkdGg9IjkiIGhlaWdodD0iMTEiIHJ4PSIyIiBmaWxsPSIjMzk0MDRhIi8+PHJlY3QgeD0iMTA5IiB5PSIxMzUiIHdpZHRoPSI5IiBoZWlnaHQ9IjExIiByeD0iMiIgZmlsbD0iIzM5NDA0YSIvPjxyZWN0IHg9IjEyMCIgeT0iMTM1IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSIxMzEiIHk9IjEzNSIgd2lkdGg9IjkiIGhlaWdodD0iMTEiIHJ4PSIyIiBmaWxsPSIjMzk0MDRhIi8+PHJlY3QgeD0iMTQyIiB5PSIxMzUiIHdpZHRoPSI5IiBoZWlnaHQ9IjExIiByeD0iMiIgZmlsbD0iIzM5NDA0YSIvPjxyZWN0IHg9IjE1MyIgeT0iMTM1IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSIxNjQiIHk9IjEzNSIgd2lkdGg9IjkiIGhlaWdodD0iMTEiIHJ4PSIyIiBmaWxsPSIjMzk0MDRhIi8+PHJlY3QgeD0iMTc1IiB5PSIxMzUiIHdpZHRoPSI5IiBoZWlnaHQ9IjExIiByeD0iMiIgZmlsbD0iI2E5YzVjZSIvPjxyZWN0IHg9IjE4NiIgeT0iMTM1IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiNhOWM1Y2UiLz48cmVjdCB4PSIxOTciIHk9IjEzNSIgd2lkdGg9IjkiIGhlaWdodD0iMTEiIHJ4PSIyIiBmaWxsPSIjYTljNWNlIi8+PHJlY3QgeD0iMjA4IiB5PSIxMzUiIHdpZHRoPSI5IiBoZWlnaHQ9IjExIiByeD0iMiIgZmlsbD0iI2E5YzVjZSIvPjxyZWN0IHg9IjIxOSIgeT0iMTM1IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiNhOWM1Y2UiLz48cmVjdCB4PSIxMCIgeT0iMTQ5IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSIyMSIgeT0iMTQ5IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSIzMiIgeT0iMTQ5IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSI0MyIgeT0iMTQ5IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiNkNjcwNDMiLz48cmVjdCB4PSI1NCIgeT0iMTQ5IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiNkNjcwNDMiLz48cmVjdCB4PSI2NSIgeT0iMTQ5IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiNkNjcwNDMiLz48cmVjdCB4PSI3NiIgeT0iMTQ5IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiNkNjcwNDMiLz48cmVjdCB4PSI4NyIgeT0iMTQ5IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiNkNjcwNDMiLz48cmVjdCB4PSI5OCIgeT0iMTQ5IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiNkNjcwNDMiLz48cmVjdCB4PSIxMDkiIHk9IjE0OSIgd2lkdGg9IjkiIGhlaWdodD0iMTEiIHJ4PSIyIiBmaWxsPSIjMzk0MDRhIi8+PHJlY3QgeD0iMTIwIiB5PSIxNDkiIHdpZHRoPSI5IiBoZWlnaHQ9IjExIiByeD0iMiIgZmlsbD0iIzM5NDA0YSIvPjxyZWN0IHg9IjEzMSIgeT0iMTQ5IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSIxNDIiIHk9IjE0OSIgd2lkdGg9IjkiIGhlaWdodD0iMTEiIHJ4PSIyIiBmaWxsPSIjMzk0MDRhIi8+PHJlY3QgeD0iMTUzIiB5PSIxNDkiIHdpZHRoPSI5IiBoZWlnaHQ9IjExIiByeD0iMiIgZmlsbD0iIzM5NDA0YSIvPjxyZWN0IHg9IjE2NCIgeT0iMTQ5IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiMzOTQwNGEiLz48cmVjdCB4PSIxNzUiIHk9IjE0OSIgd2lkdGg9IjkiIGhlaWdodD0iMTEiIHJ4PSIyIiBmaWxsPSIjYTljNWNlIi8+PHJlY3QgeD0iMTg2IiB5PSIxNDkiIHdpZHRoPSI5IiBoZWlnaHQ9IjExIiByeD0iMiIgZmlsbD0iI2E5YzVjZSIvPjxyZWN0IHg9IjE5NyIgeT0iMTQ5IiB3aWR0aD0iOSIgaGVpZ2h0PSIxMSIgcng9IjIiIGZpbGw9IiNhOWM1Y2UiLz48cmVjdCB4PSIyMDgiIHk9IjE0OSIgd2lkdGg9IjkiIGhlaWdodD0iMTEiIHJ4PSIyIiBmaWxsPSIjYTljNWNlIi8+PHJlY3QgeD0iMjE5IiB5PSIxNDkiIHdpZHRoPSI5IiBoZWlnaHQ9IjExIiByeD0iMiIgZmlsbD0iI2E5YzVjZSIvPjwvc3ZnPgo="); } catch (e) { device.log(String(e)); }
    device.setSize([80,6]);
    device.setControllableLeds(names,positions);
    device.log("RK40 network mode, XMLHttpRequest: " + typeof XMLHttpRequest);""")
    return MARK + src.replace("let failed = false;", JS.replace("TOKEN", TOKEN)+"\nlet failed = false;").replace("RK-S98 wired:", "RK-S98 wired:")

class Receiver(BaseHTTPRequestHandler):
    timeout = 2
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
            logging.info("First keyboard frame received")
        latest = (clock(), HEADER + data + bytes(134))
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()


ROOT = Path(os.environ.get("LOCALAPPDATA",".")) / "OpenRGBBridgeStartup"
START = ROOT / "Startup.ps1"
HOME = ROOT / "RK40"
APP = HOME / "bridge.py"
CFG = HOME / "config.json"
STOP = HOME / "stop"
START_SHA = "fef8f1c723f64729953c5d535d4a2930d6b500305390d7327f611dace6f4fa6e"
HOOK = r"""
    # Optional wired keyboard, independent of the OpenRGB SDK.
    try {
        $rkDir = Join-Path $dir 'RK40'
        $rkPython = (Get-Content -LiteralPath (Join-Path $rkDir 'config.json') -Raw -Encoding UTF8 | ConvertFrom-Json).python
        Start-Process -FilePath $rkPython -WorkingDirectory $rkDir -ArgumentList 'bridge.py --run' -WindowStyle Hidden
        'RK40 launch requested' | Add-Content $log
    } catch {
        "RK40 could not start: $($_.Exception.Message)" | Add-Content $log
    }
"""

def open_keyboard(hid):
    found = [d for d in hid.enumerate(0x258A,0x01AF) if
             (d["interface_number"],d["usage_page"],d["usage"],d["release_number"]) ==
             (1,0xff02,2,0x2114)]
    if len(found)!=1:
        raise OSError("Waiting for one wired RK-S98 revision 2114")
    kb = hid.device()
    kb.open_path(found[0]["path"])
    return kb

def disconnect(kb):
    if kb is not None:
        try:
            kb.close()
        except Exception:
            logging.exception("Close failed")

def stream(hid):
    kb = prev = last = None
    start = due = clock()
    errors = count = slow = 0
    total = longest = 0
    retry = 1
    try:
        while not STOP.exists():
            delay = due-clock()
            if delay > 0:
                time.sleep(min(.25,delay))
                continue
            now = clock()
            if now-start >= 60:
                logging.info("%.2f writes/s, mean %.2f ms, max gap %.2f ms, gaps >50 ms %d, errors %d",
                             count/(now-start),total/max(count,1),longest,slow,errors)
                start = now
                errors = count = slow = 0
                total = longest = 0
            item = latest
            if item is None or now-item[0] > .1:
                prev = None
                if kb is not None and (item is None or now-item[0] > 3):
                    disconnect(kb)
                    kb = None
                due = now+.02
                continue
            if item is last:
                due = now+.002
                continue
            try:
                if kb is None:
                    kb = open_keyboard(hid)
                    logging.info("Wired keyboard connected")
                    continue
                last = item
                due = now+.025
                code = kb.send_feature_report(item[1])
                end = clock()
                ms = (end-now)*1000
                if code != 520 or ms > 100:
                    raise OSError(f"Write returned {code}, {ms:.1f} ms")
                if prev is not None:
                    gap = (end-prev)*1000
                    longest = max(longest,gap)
                    slow += int(gap > 50)
                prev = end
                count += 1
                total += ms
                retry = 1
            except (OSError,RuntimeError,ValueError) as exc:
                logging.warning("%s. Retrying in %ds",exc,retry)
                errors += 1
                disconnect(kb)
                kb = prev = None
                due = clock()+retry
                retry = min(8,2*retry)
    finally:
        disconnect(kb)

def run():
    global URL
    import hid
    URL = '/frame/'+json.loads(CFG.read_text())['token']+'/'
    with HTTPServer(('127.0.0.1',6749),Receiver) as server:
        logging.basicConfig(level=logging.INFO,format='%(asctime)s %(message)s',
            handlers=[logging.handlers.RotatingFileHandler(HOME/'keyboard.log',maxBytes=512000,backupCount=2)])
        threading.Thread(target=server.serve_forever,daemon=True).start()
        logging.info("RK40 ready on loopback port 6749")
        try:
            stream(hid)
        except Exception:
            logging.exception("Worker stopped unexpectedly")
            raise
        finally:
            server.shutdown()
            logging.info("Stopped")

def write(path,data):
    temp = path.with_suffix(".rk40-new")
    temp.write_bytes(data)
    os.replace(temp,path)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def install(path):
    import hid
    if CFG.exists():
        raise SystemExit("Already installed. Use --remove before reinstalling.")
    original = path.read_bytes()
    plugin = patch(path.read_text(encoding="utf-8-sig")).encode()
    base = START.read_bytes()
    if digest(base)!=START_SHA:
        raise SystemExit("Unexpected startup version. No changes made.")
    line = b'    $rgbProcess = $null'
    updated = base.replace(line,HOOK.encode()+line,1)
    assert updated!=base
    with socket.socket() as test:
        test.bind(('127.0.0.1',6749))
    disconnect(open_keyboard(hid))
    HOME.mkdir(exist_ok=True)
    STOP.unlink(missing_ok=True)
    write(HOME/'original.js.bak',original)
    write(HOME/'startup.bak',base)
    write(APP,Path(__file__).read_bytes())
    config = dict(token=TOKEN,python=sys.executable,plugin=str(path),original=digest(original),
                  installed=digest(plugin),startup=digest(updated))
    write(CFG,json.dumps(config).encode())
    try:
        write(path,plugin)
        write(START,updated)
    except BaseException:
        write(path,original)
        write(START,base)
        CFG.unlink()
        raise
    print("Installed. Run the existing OpenRGB Bridge Startup shortcut.")

def remove():
    cfg = json.loads(CFG.read_text())
    path = Path(cfg['plugin'])
    original = (HOME/'original.js.bak').read_bytes()
    base = (HOME/'startup.bak').read_bytes()
    if (digest(original)!=cfg['original'] or digest(base)!=START_SHA
        or digest(path.read_bytes()) not in (cfg['installed'],cfg['original'])
        or digest(START.read_bytes()) not in (cfg['startup'],START_SHA)):
        raise SystemExit("Files changed since installation. No automatic overwrite.")
    STOP.touch()
    write(path,original)
    write(START,base)
    CFG.unlink()
    print("Restored native keyboard and original startup. Backups and log retained.")

if __name__=='__main__':
    if sys.argv[1:]==['--run']:
        run()
    elif sys.argv[1:]==['--remove']:
        remove()
    elif len(sys.argv)==3 and sys.argv[1]=='--install':
        install(Path(sys.argv[2]).resolve())
    else:
        raise SystemExit("Use --install PATH_TO_NATIVE_JS or --remove")
