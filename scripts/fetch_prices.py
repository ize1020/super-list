#!/usr/bin/env python3
"""Download price-transparency files for the configured branches and build data/prices.json.

Two portal families are supported:
  * Bina (binaprojects.com)    - Super Sapir   (Main.aspx / MainIO_Hok.aspx / Download.aspx)
  * Cerberus (publishedprices) - Rami Levy     (login RamiLevi, /file/json/dir, /file/d/<name>)

Run with no configured store ids -> only data/stores.json is written (pick branches from it).
"""
from __future__ import annotations

import gzip
import json
import re
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
CONFIG = json.loads((ROOT / "branches.json").read_text(encoding="utf-8"))
UA = "super-list/1.0 (personal household shopping list)"
TIMEOUT = 120

# <Kind><chain 13 digits>-<sub 3>-<store 3>-<YYYYMMDD>-<HHMMSS>   (Bina, Cerberus)
# <Kind><chain 13 digits>-<store 3>-<YYYYMMDDHHMM>                    (older portals)
FILE_RE = re.compile(r"(PriceFull|Price|PromoFull|Promo|Stores)(\d{13})-(\d{3})(?:-(\d{3}))?-(\d{8})-?(\d{4,6})", re.I)


def parse_name(name: str) -> dict | None:
    m = FILE_RE.search(name)
    if not m:
        return None
    kind, chain, a, b, day, hm = m.groups()
    return {"name": name, "kind": kind, "chain": chain, "store": b or a, "ts": day + hm.ljust(6, "0")}


def log(*a):
    print(*a, flush=True)


def open_payload(raw: bytes) -> bytes:
    if raw[:2] == b"\x1f\x8b":
        return gzip.decompress(raw)
    return raw


def parse_xml(raw: bytes) -> ET.Element:
    body = open_payload(raw)
    for enc in ("utf-8-sig", "utf-16", "cp1255"):
        try:
            text = body.decode(enc)
            text = re.sub(r"^<\?xml[^>]*\?>", "", text.strip())
            return ET.fromstring(text)
        except (UnicodeDecodeError, ET.ParseError):
            continue
    raise ValueError("could not parse XML payload")


def find_text(el: ET.Element, *names: str) -> str:
    wanted = {n.lower() for n in names}
    for child in el:
        if child.tag.lower() in wanted:
            return (child.text or "").strip()
    return ""


# ---------------------------------------------------------------- Bina
class Bina:
    def __init__(self, subdomain: str):
        self.base = f"https://{subdomain}.binaprojects.com/"
        self.s = requests.Session()
        self.s.headers["User-Agent"] = UA
        self.store_names: dict[str, str] = {}

    def read_store_select(self):
        """Select_Store.aspx returns every branch as JSON [{"Kod": "23", "Nm": "23 name"}]; the file list is capped at 1000."""
        self.s.get(self.base + "Main.aspx", timeout=TIMEOUT)
        r = self.s.get(self.base + "Select_Store.aspx", params={"_": int(time.time() * 1000)},
                       headers={"Referer": self.base + "Main.aspx"}, timeout=TIMEOUT)
        try:
            for row in r.json():
                kod = str(row.get("Kod") or "").strip()
                name = re.sub(r"^\d+\s*", "", (row.get("Nm") or "").strip())
                if kod.isdigit() and int(kod) > 0 and name:
                    self.store_names.setdefault(kod.zfill(3), name)
        except ValueError:
            log("[bina] Select_Store.aspx did not return JSON:", r.text[:200])
        log(f"[bina] {len(self.store_names)} branches from Select_Store.aspx")

    def list_files(self, store: str = "") -> list[dict]:
        if not self.store_names:
            self.read_store_select()
        params = {"_": int(time.time() * 1000)}
        if store:
            params.update({"WStore": store, "WDate": "", "WFileType": ""})
        r = self.s.get(self.base + "MainIO_Hok.aspx", params=params,
                       headers={"Referer": self.base + "Main.aspx"}, timeout=TIMEOUT)
        r.raise_for_status()
        try:
            rows = r.json()
        except ValueError:
            raise RuntimeError(f"Bina list is not JSON (status {r.status_code}): {r.text[:300]}")
        out = []
        for row in rows:
            name = row.get("FileNm") or row.get("FileName") or ""
            f = parse_name(name)
            if f:
                out.append(f)
                sname = re.sub(r"^\d+\s*", "", (row.get("Store") or "").strip())
                if sname:
                    self.store_names.setdefault(f["store"], sname)
        kinds = sorted({f["kind"] for f in out})
        log(f"[bina] {len(out)} files listed (rows={len(rows)}, kinds={kinds}, stores={len(self.store_names)})")
        if not out:
            log(f"[bina] DEBUG status={r.status_code} ct={r.headers.get('content-type')} rows={len(rows) if isinstance(rows, list) else type(rows).__name__}")
            log("[bina] DEBUG body:", r.text[:800])
        return out

    def download(self, name: str) -> bytes:
        r = self.s.get(self.base + "Download.aspx", params={"FileNm": name},
                       headers={"Referer": self.base + "Main.aspx"}, timeout=TIMEOUT)
        r.raise_for_status()
        try:
            spath = r.json()[0]["SPath"]
        except (ValueError, KeyError, IndexError):
            # some Bina portals stream the file directly
            if r.content[:2] == b"\x1f\x8b" or r.content.lstrip()[:1] == b"<":
                return r.content
            raise RuntimeError(f"Bina download answer not understood: {r.text[:300]}")
        f = self.s.get(spath, timeout=TIMEOUT)
        f.raise_for_status()
        return f.content


# ---------------------------------------------------------------- Cerberus
class Cerberus:
    def __init__(self, username: str, password: str = ""):
        self.base = "https://url.publishedprices.co.il"
        self.s = requests.Session()
        self.s.headers["User-Agent"] = UA
        self.username, self.password = username, password
        self.csrf = ""

    def _csrf(self, html: str) -> str:
        m = re.search(r'name="csrftoken"\s+(?:content|value)="([^"]+)"', html) or \
            re.search(r'(?:content|value)="([^"]+)"\s+name="csrftoken"', html)
        if not m:
            raise RuntimeError("csrftoken not found on Cerberus page")
        return m.group(1)

    def login(self):
        r = self.s.get(self.base + "/login", timeout=TIMEOUT)
        token = self._csrf(r.text)
        r = self.s.post(self.base + "/login/user", timeout=TIMEOUT,
                        data={"r": "", "username": self.username, "password": self.password,
                              "Submit": "Sign in", "csrftoken": token})
        r.raise_for_status()
        log(f"[cerberus] DEBUG login post status={r.status_code} url={r.url}")
        page = self.s.get(self.base + "/file", timeout=TIMEOUT)
        log(f"[cerberus] DEBUG /file status={page.status_code} len={len(page.text)} login_page={'Client Login' in page.text}")
        if "Client Login" in page.text and "logout" not in page.text.lower():
            raise RuntimeError("Cerberus login did not stick")
        self.csrf = self._csrf(page.text)

    def list_files(self) -> list[dict]:
        self.login()
        r = self.s.post(self.base + "/file/json/dir", timeout=TIMEOUT,
                        data={"iDisplayLength": 100000, "iDisplayStart": 0, "sSearch": "",
                              "csrftoken": self.csrf})
        r.raise_for_status()
        try:
            rows = r.json().get("aaData", [])
        except ValueError:
            log(f"[cerberus] DEBUG dir not JSON status={r.status_code}:", r.text[:800])
            rows = []
        out = []
        for row in rows:
            f = parse_name(row.get("fname") or row.get("name") or "")
            if f:
                out.append(f)
        kinds = sorted({f["kind"] for f in out})
        log(f"[cerberus:{self.username}] {len(out)} files listed (rows={len(rows)}, kinds={kinds})")
        if not out:
            log(f"[cerberus] DEBUG status={r.status_code} ct={r.headers.get('content-type')} rows={len(rows)}")
            log("[cerberus] DEBUG body:", r.text[:800])
        return out

    def download(self, name: str) -> bytes:
        r = self.s.get(f"{self.base}/file/d/{name}", timeout=TIMEOUT)
        r.raise_for_status()
        return r.content


# ---------------------------------------------------------------- parsing
def parse_stores(raw: bytes) -> list[dict]:
    root = parse_xml(raw)
    stores = []
    for el in root.iter():
        if el.tag.lower() in ("store", "branch"):
            sid = find_text(el, "StoreId", "StoreID", "BranchId")
            if not sid:
                continue
            stores.append({"id": sid.zfill(3), "name": find_text(el, "StoreName", "BranchName"),
                           "address": find_text(el, "Address"), "city": find_text(el, "City")})
    return stores


def parse_prices(raw: bytes) -> dict[str, dict]:
    root = parse_xml(raw)
    items = {}
    for el in root.iter():
        if el.tag.lower() != "item":
            continue
        code = find_text(el, "ItemCode")
        if not code:
            continue
        try:
            price = float(find_text(el, "ItemPrice") or "0")
        except ValueError:
            continue
        items[code] = {
            "n": find_text(el, "ItemName"),
            "m": find_text(el, "ManufacturerName"),
            "q": find_text(el, "Quantity"),
            "u": find_text(el, "UnitQty"),
            "w": find_text(el, "bIsWeighted") == "1",
            "p": price,
        }
    return items


def newest(files: list[dict], kind: str, store: str | None = None) -> dict | None:
    cands = [f for f in files if f["kind"].lower() == kind.lower() and (store is None or f["store"] == store)]
    return max(cands, key=lambda f: f["ts"]) if cands else None


# ---------------------------------------------------------------- main
def main() -> int:
    DATA.mkdir(exist_ok=True)
    stores_out, prices_by_chain, meta = {}, {}, {}
    failures = []

    for key, cfg in CONFIG["chains"].items():
        label = cfg["label"]
        try:
            portal = Bina(cfg["subdomain"]) if cfg["portal"] == "bina" else Cerberus(cfg["username"], cfg.get("password", ""))
            files = portal.list_files()
            sf = newest(files, "Stores")
            if sf:
                stores_out[key] = {"label": label, "stores": parse_stores(portal.download(sf["name"]))}
                known = {st["id"] for st in stores_out[key]["stores"]}
                for sid, sname in getattr(portal, "store_names", {}).items():
                    if sid not in known:
                        stores_out[key]["stores"].append({"id": sid, "name": sname, "address": "", "city": ""})
                log(f"[{key}] {len(stores_out[key]['stores'])} branches")
            else:
                names = getattr(portal, "store_names", {})
                ids = sorted(set(names) | {f["store"] for f in files if f["kind"].lower() in ("pricefull", "price")})
                stores_out[key] = {"label": label, "stores": [{"id": i, "name": names.get(i, f"סניף {i}"), "address": "", "city": ""} for i in ids]}
                log(f"[{key}] no Stores file, {len(ids)} branches from the file list")

            store_id = cfg.get("store_id", "")
            store_id = store_id.zfill(3) if store_id else ""
            if not store_id:
                log(f"[{key}] store_id not configured - skipping prices")
                continue
            pf = newest(files, "PriceFull", store_id)
            if not pf and isinstance(portal, Bina):
                files = portal.list_files(store_id)
                pf = newest(files, "PriceFull", store_id)
            if not pf:
                raise RuntimeError(f"no PriceFull file for store {store_id}")
            items = parse_prices(portal.download(pf["name"]))
            for inc in sorted((f for f in files if f["kind"].lower() == "price" and f["store"] == store_id and f["ts"] > pf["ts"]),
                              key=lambda f: f["ts"]):
                try:
                    items.update(parse_prices(portal.download(inc["name"])))
                except Exception as e:  # noqa: BLE001
                    log(f"[{key}] incremental {inc['name']} skipped: {e}")
            prices_by_chain[key] = items
            sname = next((s["name"] for s in stores_out[key]["stores"] if s["id"] == store_id), store_id)
            meta[key] = {"label": label, "store_id": store_id, "store_name": sname, "file_ts": pf["ts"], "items": len(items)}
            log(f"[{key}] {len(items)} items from {pf['name']}")
        except Exception as e:  # noqa: BLE001
            failures.append(f"{key}: {e}")
            log(f"[{key}] FAILED: {e}")

    (DATA / "stores.json").write_text(json.dumps(stores_out, ensure_ascii=False, indent=1), encoding="utf-8")

    if prices_by_chain:
        merged: dict[str, dict] = {}
        for key, items in prices_by_chain.items():
            for code, it in items.items():
                row = merged.setdefault(code, {"c": code, "n": it["n"], "m": it["m"], "q": it["q"], "u": it["u"], "w": it["w"], "p": {}})
                if not row["n"] and it["n"]:
                    row["n"] = it["n"]
                row["p"][key] = it["p"]
        out = {
            "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "chains": meta,
            "items": sorted(merged.values(), key=lambda r: r["n"]),
        }
        (DATA / "prices.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        log(f"prices.json: {len(merged)} distinct barcodes")

    if failures:
        log("FAILURES:", *failures, sep="\n  ")
        return 0 if stores_out else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
