"""One-off probe: search the Select_Store list of the Bina portal."""
import sys
sys.path.insert(0, "scripts")
from fetch_prices import Bina, log
needle = sys.argv[1] if len(sys.argv) > 1 else "אלעזר"
b = Bina("supersapir"); b.read_store_select()
log("--- hits:", {k: v for k, v in b.store_names.items() if needle in v})
log("--- all:", sorted(b.store_names.items(), key=lambda kv: int(kv[0])))
