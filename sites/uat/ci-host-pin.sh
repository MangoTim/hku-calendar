#!/usr/bin/env bash
# ci-host-pin.sh — keep the CI host's ARP entry pointing at the CI host.
#
# WHY THIS EXISTS
#
# On some LANs more than one machine answers for the CI host's IP address.
# The lab this was written for is one of them: a filer on the corporate
# network also replies to ARP requests for the CI host's address, and it
# does so with its OWN hardware address. The kernel keeps whichever reply
# arrives last, so roughly half the time a site resolved the CI host to the
# wrong machine — and every image pull then failed with a refused or timed
# out connection, with nothing at all wrong with the registry.
#
# The fix is to pin the neighbour entry to the machine that actually serves
# the registry. The pin is not a guess: this script asks the LAN who
# answers, tries each candidate until one of them serves the registry, and
# keeps that one. So it also survives the CI host being rebuilt with a new
# hardware address, which a hard-coded MAC would not.
#
# It is installed as a systemd unit and runs at every boot. It can also be
# run by hand at any time:
#
#     CI_HOST=192.168.147.110 CI_REGISTRY_PORT=8082 ./ci-host-pin.sh
#
# Exit status 0 means the entry is pinned to a machine that answers.

set -uo pipefail

CI_HOST="${CI_HOST:-}"
CI_REGISTRY_PORT="${CI_REGISTRY_PORT:-8082}"
CI_INTERFACE="${CI_INTERFACE:-ens192}"
CI_PROBE_URL="${CI_PROBE_URL:-http://${CI_HOST}:${CI_REGISTRY_PORT}/v2/}"
CI_PROBE_ATTEMPTS="${CI_PROBE_ATTEMPTS:-3}"
CI_PROBE_WAIT="${CI_PROBE_WAIT:-10}"

if [ -z "${CI_HOST}" ]; then
    echo "ERROR: CI_HOST is not set." >&2
    exit 1
fi

log() { echo "[ci-host-pin] $*"; }

# --- who answers for this address ------------------------------------------
#
# arping asks every machine on the segment and lists each one that replies,
# so a contested address shows up with more than one hardware address.
candidates=()
if command -v arping >/dev/null 2>&1; then
    while read -r mac; do
        [ -n "${mac}" ] && candidates+=("${mac}")
    done < <(
        arping -I "${CI_INTERFACE}" -c 3 -w 4 "${CI_HOST}" 2>/dev/null \
            | grep -oE '\[[0-9A-Fa-f]{2}(:[0-9A-Fa-f]{2}){5}\]' \
            | tr -d '[]' | tr 'A-F' 'a-f' | sort -u
    )
fi

if [ "${#candidates[@]}" -eq 0 ]; then
    # arping is not installed, or nobody answered this time round: fall back
    # to whatever address the kernel already learned.
    known="$(ip neigh show "${CI_HOST}" 2>/dev/null | awk '{print $5}' | head -1)"
    [ -n "${known}" ] && candidates+=("${known}")
fi

if [ "${#candidates[@]}" -eq 0 ]; then
    log "WARNING: nothing answered for ${CI_HOST} yet — leaving the neighbour table alone"
    exit 1
fi

log "${CI_HOST} is answered by ${#candidates[@]} machine(s): ${candidates[*]}"
if [ "${#candidates[@]}" -gt 1 ]; then
    log "the address is CONTESTED — the pull would fail about half the time without this"
fi

# --- keep the one that actually serves the registry ------------------------
for mac in "${candidates[@]}"; do
    ip neigh replace "${CI_HOST}" lladdr "${mac}" dev "${CI_INTERFACE}" nud permanent 2>/dev/null

    ok=1
    for attempt in $(seq 1 "${CI_PROBE_ATTEMPTS}"); do
        if curl -fsS -m 5 -o /dev/null "${CI_PROBE_URL}" 2>/dev/null; then
            ok=0
            break
        fi
        [ "${attempt}" -lt "${CI_PROBE_ATTEMPTS}" ] && sleep "${CI_PROBE_WAIT}"
    done

    if [ "${ok}" -eq 0 ]; then
        log "pinned ${CI_HOST} -> ${mac} (it serves ${CI_PROBE_URL})"
        exit 0
    fi
    log "  ${mac} does not serve the registry — trying the next one"
done

log "ERROR: none of the candidates serves ${CI_PROBE_URL}"
exit 1
