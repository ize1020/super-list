"""One-off probe of the Bina portal: which chains (Reshet) it hosts and where a branch hides."""
import re, sys, json, time
sys.path.insert(0, "scripts")
from fetch_prices import Bina, parse_stores, parse_xml, log, TIMEOUT

needle = sys.argv[1] if len(sys.argv) > 1 else "אלעזר"
b = Bina("supersapir")
html = b.s.get(b.base + "Main.aspx", timeout=TIMEOUT).text
for sid in ("wReshet", "wStore", "wFileType"):
    m = re.search(r'<select[^>]*id="%s"[^>]*>(.*?)</select>' % sid, html, re.S | re.I)
    log(f"--- select {sid}:", (m.group(1).strip()[:1500] if m else "not found"))
log("--- script hints:", re.findall(r"MainIO_Hok\.aspx[^\"']{0,200}", html)[:5])

rows = b.s.get(b.base + "MainIO_Hok.aspx", params={"_": int(time.time()*1000)},
               headers={"Referer": b.base + "Main.aspx"}, timeout=TIMEOUT).json()
log("--- distinct (Company, chain, Reshet):", sorted({(r.get("Company"), r["FileNm"][-45:-24][:13] if False else re.search(r"(\d{13})", r["FileNm"]).group(1), (r.get("Reshet") or "").strip()) for r in rows if re.search(r"\d{13}", r["FileNm"])}))
stores_files = sorted({r["FileNm"] for r in rows if r["FileNm"].lower().startswith("stores")})
log("--- Stores files:", stores_files)
for name in stores_files:
    st = parse_stores(b.download(name))
    hits = [s for s in st if needle in s["name"] or needle in s["address"] or needle in s["city"]]
    log(f"{name}: {len(st)} stores, hits for {needle!r}: {hits}")
# try the other Reshet values
for reshet in ("1", "2", "3", "4", "5"):
    try:
        r = b.s.get(b.base + "MainIO_Hok.aspx", params={"WReshet": reshet, "WStore": "", "WFileType": "", "WDate": "", "_": int(time.time()*1000)},
                    headers={"Referer": b.base + "Main.aspx"}, timeout=TIMEOUT)
        rr = r.json()
        names = sorted({(re.search(r"(\d{13})", x["FileNm"]).group(1), (x.get("Store") or "").strip()) for x in rr if re.search(r"\d{13}", x["FileNm"])})
        hit = [n for n in names if needle in n[1]]
        log(f"--- WReshet={reshet}: {len(rr)} rows, {len(names)} stores, hits: {hit}")
    except Exception as e:
        log(f"--- WReshet={reshet}: {e}")
# rows mentioning the needle in the plain list
log("--- rows with needle:", sorted({(r["FileNm"], r.get("Store")) for r in rows if needle in (r.get("Store") or "")})[:5])
