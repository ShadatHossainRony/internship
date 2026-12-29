#!/bin/sh
# The test that judges each commit in git bisect run (§18): 0 = good, 1 = bad, 125 = skip.
cd day-12/backend || exit 125
uv run -q pytest -q -p no:cacheprovider tests/api/test_files.py tests/services/test_file_service.py > /dev/null 2>&1
code=$?
[ "$code" -le 1 ] && exit "$code"
exit 125
