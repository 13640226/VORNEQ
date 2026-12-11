#!/bin/sh
# Synthetic, disposable SQLite or PG18.7. Every invocation records its own exit.
set -eu
stage=runtime_identity
trap 'code=$?; printf "E_RUN_EXIT stage=%s code=%s\n" "$stage" "$code"' 0
test "$(id -u)" = 1001
test -z "${VORNEQ_AI_LEDGER_DATABASE_URL:-}"
case "$TREE" in fix05e|fix05e-r1) ;; *) exit 91;; esac
python -I -B /harness/verify_env.py
stage=copy_source
cp -r /src /tmp/app
cd /tmp/app
stage=translations
pybabel --version
find . -path ./node_modules -prune -o -type f -name django.po -exec sh -ec 'for po do pybabel compile -i "$po" -o "${po%.po}.mo"; done' sh {} +
echo PREPARATION_TRANSLATIONS_PASS
stage=fixture_contract_preflight
PYTHONPATH=/tmp/app:/harness python -B /harness/fixture_preflight.py > "/out/${DB_LABEL}-${TREE}-fixture-preflight.json"
cat "/out/${DB_LABEL}-${TREE}-fixture-preflight.json"
stage=django_check
python -c 'import django; assert django.get_version()=="5.2.19"; print("DJANGO_VERSION="+django.get_version())'
python manage.py check
stage=collectstatic
python manage.py collectstatic --noinput -v 0
echo PREPARATION_COMPLETE
export VORNEQ_QUARANTINE_CI_DB_TEST_MODE=DISPOSABLE_DJANGO_TEST_ONLY
export PYTHONPATH=/harness
rc=0
run_test() {
    label="$1"; shift
    log="/out/${DB_LABEL}-${TREE}-${label}.log"
    stage="test_$label"
    test ! -e "$log"
    echo "TEST_START $label"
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
if ! grep -Eq '^Ran 83 tests? in ' "/out/${DB_LABEL}-${TREE}-studio.log"; then rc=1; fi
run_test differential differential_tests
if ! grep -Eq '^Ran 5 tests? in ' "/out/${DB_LABEL}-${TREE}-differential.log" || ! grep -qx 'OK' "/out/${DB_LABEL}-${TREE}-differential.log"; then rc=1; fi
set -- apps.ai_core.tests.test_music_core_fix05b_stream \
    apps.ai_core.tests.test_music_core_v2 apps.ai_core.tests.test_music_core_v2_compat \
    apps.ai_core.tests.test_music_core_v2_fix01 apps.ai_core.tests.test_music_core_v2_fix02 \
    apps.ai_core.tests.test_music_core_v2_fix03 apps.ai_core.tests.test_music_core_v2_fix04 \
    apps.ai_core.tests.test_music_core_v2_fix05 apps.ai_core.tests.test_music_core_v2_fix06 \
    apps.ai_core.tests.test_music_core_v2_fix07
set -- "$@" apps.ai_core.tests.test_music_core_fix05c_text
n=100
run_test core "$@"
if ! grep -Eq "^Ran $n tests? in " "/out/${DB_LABEL}-${TREE}-core.log" || ! grep -qx 'OK' "/out/${DB_LABEL}-${TREE}-core.log"; then rc=1; fi
run_test streaming fix05d_tests
if ! grep -Eq '^Ran 18 tests? in ' "/out/${DB_LABEL}-${TREE}-streaming.log" || ! grep -qx 'OK' "/out/${DB_LABEL}-${TREE}-streaming.log"; then rc=1; fi
run_test optimization optimization_tests
if ! grep -Eq '^Ran 11 tests? in ' "/out/${DB_LABEL}-${TREE}-optimization.log" || ! grep -qx 'OK' "/out/${DB_LABEL}-${TREE}-optimization.log"; then rc=1; fi
if [ "$TREE" = fix05e-r1 ]; then
    run_test hotpath hotpath_tests
    if ! grep -Eq '^Ran 8 tests? in ' "/out/${DB_LABEL}-${TREE}-hotpath.log" || ! grep -qx 'OK' "/out/${DB_LABEL}-${TREE}-hotpath.log"; then rc=1; fi
fi
stage=complete
echo "E_RUN_COMPLETE rc=$rc"
exit "$rc"
