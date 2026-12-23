#!/bin/bash
# All tests and two chaos runs, in parallel groups. Usage: scripts/check.sh [log directory]
cd "$(dirname "$0")/.." || exit 2
# Temporary files stay beside the project. The internal disk still needs room: swap lives there.
export TMPDIR="$PWD/.runtime/tmp"; mkdir -p "$TMPDIR"
for V in "$PWD" /System/Volumes/Data; do F=$(df -k "$V" 2>/dev/null | awk 'NR==2{print $4}'); [ "${F:-9999999}" -lt 1200000 ] && { echo "less than 1.2 GB free on $V: not started"; exit 3; }; done
scripts/pg.sh test init && scripts/pg.sh test start || exit 2; export CME_PG_SOCK="$PWD/.runtime/sock-test"
L="${1:-.runtime/check}"; mkdir -p "$L"; P=.venv/bin
$P/pytest -q -n 2 tests/evaluation >"$L/scenarios.log" 2>&1 & a=$!
$P/pytest -q -n 2 tests/integration/test_service.py tests/integration/test_any_product.py tests/integration/test_fifth_review.py >"$L/service.log" 2>&1 & b=$!
$P/pytest -q -n 2 --durations=15 tests/security tests/integration --ignore tests/integration/test_service.py --ignore tests/integration/test_any_product.py --ignore tests/integration/test_fifth_review.py --ignore tests/integration/test_sales_loop.py --ignore tests/integration/test_third_review.py --ignore tests/integration/test_opportunity_to_sale.py --ignore tests/integration/test_deals.py --ignore tests/integration/test_company_merge.py --ignore tests/integration/test_personal_data.py >"$L/core.log" 2>&1 & c=$!
$P/pytest -q -n 2 tests/integration/test_sales_loop.py tests/integration/test_third_review.py tests/integration/test_opportunity_to_sale.py tests/integration/test_deals.py tests/integration/test_company_merge.py tests/integration/test_personal_data.py >"$L/sales.log" 2>&1 & e=$!
$P/python simulations/chaos.py 20 "${SEED:-1}" >"$L/chaos.log" 2>&1 & d=$!
rc=0; for p in $a $b $c $d $e; do wait $p || rc=1; done
for f in scenarios service core sales; do echo "$f: $(tail -1 "$L/$f.log")"; done; echo "chaos: $(grep -E 'passed' "$L/chaos.log" || tail -1 "$L/chaos.log")"
exit $rc
