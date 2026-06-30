#!/usr/bin/env bash
# Download the real SEBI Master Circulars for Stock Brokers (2023–2025) into
# corpus/sebi/, then extract text to corpus/sebi/txt/. Reproducible corpus for
# the Evolution timeline. Run from the repo root.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p corpus/sebi/txt
UA="Mozilla/5.0"

# date | SEBI landing page (the PDF lives in an iframe on each page)
pages=(
  "2023-05-17|https://www.sebi.gov.in/legal/master-circulars/may-2023/master-circular-for-stock-brokers_71265.html"
  "2024-05-22|https://www.sebi.gov.in/legal/master-circulars/may-2024/master-circular-for-stock-brokers_83521.html"
  "2024-08-09|https://www.sebi.gov.in/legal/master-circulars/aug-2024/master-circular-for-stock-brokers_85605.html"
  "2025-06-23|https://www.sebi.gov.in/legal/master-circulars/jun-2025/master-circular-for-stock-brokers_94623.html"
)

for e in "${pages[@]}"; do
  d="${e%%|*}"; u="${e##*|}"
  pdf=$(curl -sS -m 30 -A "$UA" "$u" | grep -oiE 'https://www\.sebi\.gov\.in/sebi_data/[a-z0-9_./%-]+\.pdf' | head -1)
  [ -z "$pdf" ] && { echo "$d: no PDF link found, skipping"; continue; }
  out="corpus/sebi/stock_brokers_master_circular_${d}.pdf"
  curl -sS -m 120 -A "$UA" "$pdf" -o "$out"
  echo "$d -> $out ($(wc -c <"$out") bytes)"
done

# extract text (needs: pip install pypdf)
python3 - <<'PY'
from pypdf import PdfReader
import glob, os
for f in sorted(glob.glob("corpus/sebi/*.pdf")):
    full = "\n".join((p.extract_text() or "") for p in PdfReader(f).pages)
    out = "corpus/sebi/txt/" + os.path.basename(f).replace(".pdf", ".txt")
    open(out, "w", encoding="utf-8", errors="ignore").write(full)
    print("text:", out, len(full), "chars")
PY
echo "done."
