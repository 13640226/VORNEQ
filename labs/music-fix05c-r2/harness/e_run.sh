#!/bin/sh
# Synthetic, disposable SQLite or PG18.7. Every invocation records its own exit.
set -eu
test "$(id -u)" = 1001
test -z "${VORNEQ_AI_LEDGER_DATABASE_URL:-}"
case "$TREE" in fix05b|fix05c) ;; *) exit 91;; esac
python -I -B /harness/verify_env.py
cp -r /src /tmp/app
cd /tmp/app
for po in $(find . -path ./node_modules -prune -o -name django.po -print); do pybabel compile -q -i "$po" -o "${po%.po}.mo"; done
python manage.py check
python manage.py collectstatic --noinput -v 0
export VORNEQ_QUARANTINE_CI_DB_TEST_MODE=DISPOSABLE_DJANGO_TEST_ONLY
export PYTHONPATH=/harness
rc=0
run_test() {
    label="$1"; shift
    log="/out/${DB_LABEL}-${TREE}-${label}.log"
    test ! -e "$log"
    if python manage.py test "$@" --noinput --verbosity 2 >"$log" 2>&1; then
        echo "TEST_EXIT $label 0"
    else
        code=$?
        echo "TEST_EXIT $label $code"
        rc=1
    fi
    tail -n 12 "$log"
}
run_test integration r2tests
if ! grep -Eq '^Ran 16 tests? in ' "/out/${DB_LABEL}-${TREE}-integration.log" || ! grep -qx 'OK' "/out/${DB_LABEL}-${TREE}-integration.log"; then rc=1; fi
run_test studio apps.music_studio
set -- apps.ai_core.tests.test_music_core_fix05b_stream \
    apps.ai_core.tests.test_music_core_v2 apps.ai_core.tests.test_music_core_v2_compat \
    apps.ai_core.tests.test_music_core_v2_fix01 apps.ai_core.tests.test_music_core_v2_fix02 \
    apps.ai_core.tests.test_music_core_v2_fix03 apps.ai_core.tests.test_music_core_v2_fix04 \
    apps.ai_core.tests.test_music_core_v2_fix05 apps.ai_core.tests.test_music_core_v2_fix06 \
    apps.ai_core.tests.test_music_core_v2_fix07
n=94
if [ "$TREE" = fix05c ]; then
    set -- "$@" apps.ai_core.tests.test_music_core_fix05c_text
    n=100
fi
run_test core "$@"
if ! grep -Eq "^Ran $n tests? in " "/out/${DB_LABEL}-${TREE}-core.log" || ! grep -qx 'OK' "/out/${DB_LABEL}-${TREE}-core.log"; then rc=1; fi
echo "E_RUN_COMPLETE rc=$rc"
exit "$rc"
