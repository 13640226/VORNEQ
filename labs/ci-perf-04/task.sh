#!/bin/bash
set -Eeuo pipefail
export HOME=/tmp PYTHONDONTWRITEBYTECODE=1
test "$(id -u)" = 1001
if command -v sudo >/dev/null 2>&1; then exit 91; fi
mode="$1"; shift
seconds(){ python -I -B -c 'import sys;print((int(sys.argv[2])-int(sys.argv[1]))/1e9)' "$1" "$2"; }
prepare(){
    while IFS= read -r -d '' po; do
        pybabel compile -i "$po" -o "${po%.po}.mo"
    done < <(find . -path ./node_modules -prune -o -name django.po -print0)
    python manage.py collectstatic --noinput
}
copy(){
    local start
    start=$(date +%s%N)
    cp -r "$1" /tmp/app
    cd /tmp/app
    echo "COPY_S $(seconds "$start" "$(date +%s%N)")"
}
case "$mode" in
 prepare)
    copy /src
    start=$(date +%s%N);prepare
    cp -a /tmp/app/. /prepared/
    echo "SHARED_PREPARE_S $(seconds "$start" "$(date +%s%N)")"
    ;;
 migrate)
    copy /src
    python manage.py migrate --noinput
    ;;
 static|adaptive)
    test "$#" = 1
    if [[ "$mode" == static ]]; then
        copy /src
        start=$(date +%s%N);prepare
        echo "PREPARE_S $(seconds "$start" "$(date +%s%N)")"
    else
        copy /prepared
        echo "PREPARE_S 0"
    fi
    start=$(date +%s%N)
    python manage.py check
    echo "CHECK_S $(seconds "$start" "$(date +%s%N)")"
    python -I -B /harness/native.py "$1"
    ;;
 *) exit 91;;
esac
