#!/bin/sh
# checkall.sh [slug ...] -- check.py on every (or the named) converted paper, warnings and failures only
cd "$(dirname "$0")"
SL="${*:-tailplace reentry flashns host steptax shuffletc flashindex flashdelta fastmuon bf16floor packed-attn gpu-remeasurement}"
for s in $SL; do echo "=== $s"; python3 fp.py check.py out/$s 2612-$s $s 2>&1 | grep -E "WARN|FAIL|RESULT|fidelity" | cut -c1-330; done
