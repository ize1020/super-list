"""One-off probe: the Select_Reshet / Select_Store endpoints of the Bina portal."""
import re, sys, time
sys.path.insert(0, "scripts")
from fetch_prices import Bina, log, TIMEOUT

needle = sys.argv[1] if len(sys.argv) > 1 else "אלעזר"
b = Bina("supersapir")
b.s.get(b.base + "Main.aspx", timeout=TIMEOUT)
hdr = {"Referer": b.base + "Main.aspx"}
r = b.s.get(b.base + "Select_Reshet.aspx", params={"_": int(time.time()*1000)}, headers=hdr, timeout=TIMEOUT)
log(f"--- Select_Reshet status={r.status_code} ct={r.headers.get('content-type')} len={len(r.text)}")
log("--- Select_Reshet body:", r.text[:1500].replace("\n", " "))
reshet_vals = re.findall(r'value="([^"]*)"', r.text)
for rv in [""] + reshet_vals[:20]:
    for pname in ("WReshet", "wReshet", "Reshet"):
        rr = b.s.get(b.base + "Select_Store.aspx", params={pname: rv, "_": int(time.time()*1000)}, headers=hdr, timeout=TIMEOUT)
        opts = re.findall(r'<option[^>]*value="([^"]*)"[^>]*>(.*?)</option>', rr.text, re.S | re.I)
        hits = [o for o in opts if needle in o[1]]
        log(f"--- Select_Store {pname}={rv!r}: status={rr.status_code} len={len(rr.text)} options={len(opts)} hits={hits}")
        if opts and not rv:
            log("--- sample:", opts[:5], "...", opts[-5:])
        if rv == "" :
            break
    if rv == "" and not opts:
        log("--- raw Select_Store body:", rr.text[:800].replace("\n", " "))
