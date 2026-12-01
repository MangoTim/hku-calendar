#!/usr/bin/env bash
# check-sync.sh — prove that the three site bundles are the SAME code.
#
#     bash sites/check-sync.sh
#
# The three bundles differ in exactly two things: `site.conf` (the role, the
# user, the port, the database) and `README.md` (which names the
# environment). Everything else — `install.sh`, `pg-init.d/10-init.sh`,
# `env.list.template`, `pipeline_ssh.pub` — must be byte-identical, because a
# fix that lands in one bundle and not in the others is a bug that only shows
# up in one environment.
#
# This is the check that would have caught the SELinux labelling fix landing
# in the DEV bundle only, which is exactly how it happened.
#
# It exits non-zero and names the file when something is out of sync.

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENVS=(dev uat prod)

# The files that MUST be identical in every bundle.
SHARED=(
    install.sh
    pg-init.d/10-init.sh
    env.list.template
    pipeline_ssh.pub
)

# The files that MUST differ — they name the environment.
PER_ENV=(
    site.conf
    README.md
)

rc=0

echo "=== the files that must be identical ==="
for f in "${SHARED[@]}"; do
    first=""
    bad=0
    for e in "${ENVS[@]}"; do
        path="${HERE}/${e}/${f}"
        if [ ! -f "${path}" ]; then
            echo "  MISSING     ${e}/${f}"
            bad=1
            continue
        fi
        sum="$(md5sum "${path}" | cut -d' ' -f1)"
        if [ -z "${first}" ]; then
            first="${sum}"
        elif [ "${sum}" != "${first}" ]; then
            echo "  OUT OF SYNC ${e}/${f}  ${sum}  !=  ${first}"
            bad=1
        fi
    done
    if [ "${bad}" -eq 0 ]; then
        echo "  OK          ${f}  (${first})"
    else
        rc=1
    fi
done

echo ""
echo "=== the files that must differ ==="
for f in "${PER_ENV[@]}"; do
    sums=""
    bad=0
    for e in "${ENVS[@]}"; do
        path="${HERE}/${e}/${f}"
        if [ ! -f "${path}" ]; then
            echo "  MISSING     ${e}/${f}"
            bad=1
            continue
        fi
        sums="${sums} $(md5sum "${path}" | cut -d' ' -f1)"
    done
    # Three identical checksums would mean the file does NOT name the
    # environment — which for site.conf is a real bug.
    uniq_count="$(echo ${sums} | tr ' ' '\n' | grep -v '^$' | sort -u | wc -l)"
    if [ "${bad}" -eq 0 ] && [ "${uniq_count}" -ge 2 ]; then
        echo "  OK          ${f}  (${uniq_count} distinct values)"
    else
        echo "  PROBLEM     ${f}  — every environment has the same one"
        rc=1
    fi
done

echo ""
if [ "${rc}" -eq 0 ]; then
    echo "The three site bundles are in sync."
else
    echo "The site bundles are OUT OF SYNC — see above."
fi
exit "${rc}"
