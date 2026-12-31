"""One-off probe of the Bina portal: endpoints referenced by the page, and the full store list by other means."""
import re, sys, time
sys.path.insert(0, "scripts")
from fetch_prices import Bina, log, TIMEOUT

needle = sys.argv[1] if len(sys.argv) > 1 else "אלעזר"
b = Bina("supersapir")
html = b.s.get(b.base + "Main.aspx", timeout=TIMEOUT).text
log("--- endpoints in page:", sorted(set(re.findall(r"[\w/]+\.(?:aspx|ashx|asmx|php)(?:\?[^\"'\s)]*)?", html))))
for m in re.finditer(r"wStore", html):
    log("--- wStore ctx:", html[max(0, m.start()-250):m.start()+250].replace("\n", " "))
    break
scripts = re.findall(r'<script[^>]*src="([^"]+)"', html)
log("--- external scripts:", scripts)
for src in scripts:
    if src.startswith("http") and "binaprojects" not in src:
        continue
    url = src if src.startswith("http") else b.base + src.lstrip("/")
    try:
        js = b.s.get(url, timeout=TIMEOUT).text
        if "wStore" in js or "MainIO" in js:
            for m in re.finditer(r"(?:ajax|\.get|\.post|url)\s*[:(]\s*[\"']([^\"']+)", js):
                log(f"--- {src} url:", m.group(1))
            i = js.find("wStore"); log(f"--- {src} wStore ctx:", js[max(0, i-300):i+400].replace("\n", " "))
    except Exception as e:
        log("script fetch failed", src, e)
# every distinct store string in the capped list, so the user can recognise names
rows = b.s.get(b.base + "MainIO_Hok.aspx", params={"_": int(time.time()*1000)}, headers={"Referer": b.base + "Main.aspx"}, timeout=TIMEOUT).json()
log("--- store strings:", sorted({(r.get("Store") or "").strip() for r in rows}))
