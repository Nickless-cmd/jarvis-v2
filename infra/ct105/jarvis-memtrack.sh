#!/bin/sh
# Lightweight cgroup sampling. Values are MiB; -1 means unavailable.
CGROUP_ROOT=${JARVIS_MEMTRACK_CGROUP_ROOT:-/sys/fs/cgroup}
LOG_FILE=${JARVIS_MEMTRACK_LOG:-/var/log/jarvis-memtrack.log}

mib() {
    case "$1" in
        ''|*[!0-9]*) printf '%s' -1 ;;
        *) printf '%s' "$(( $1 / 1048576 ))" ;;
    esac
}

metric() {
    [ -r "$1" ] || { printf '%s' -1; return; }
    value=$(cat "$1" 2>/dev/null)
    mib "$value"
}

stat_metric() {
    [ -r "$1" ] || { printf '%s' -1; return; }
    value=$(awk -v key="$2" '$1 == key { print $2; found=1; exit } END { if (!found) print "-1" }' "$1" 2>/dev/null)
    mib "$value"
}

sample() {
    label=$1
    unit=$2
    group=$(systemctl show "$unit" -p ControlGroup --value 2>/dev/null)
    pid=$(systemctl show "$unit" -p ExecMainPID --value 2>/dev/null)
    case "$pid" in ''|*[!0-9]*) pid=0 ;; esac
    case "$group" in
        /system.slice/*|/user.slice)
            path=$CGROUP_ROOT$group
            printf ' %s_pid=%s %s_current_mib=%s %s_anon_mib=%s %s_file_mib=%s %s_shmem_mib=%s %s_swap_mib=%s' \
                "$label" "$pid" "$label" "$(metric "$path/memory.current")" \
                "$label" "$(stat_metric "$path/memory.stat" anon)" \
                "$label" "$(stat_metric "$path/memory.stat" file)" \
                "$label" "$(stat_metric "$path/memory.stat" shmem)" \
                "$label" "$(metric "$path/memory.swap.current")"
            ;;
        *)
            printf ' %s_pid=%s %s_current_mib=-1 %s_anon_mib=-1 %s_file_mib=-1 %s_shmem_mib=-1 %s_swap_mib=-1' \
                "$label" "$pid" "$label" "$label" "$label" "$label" "$label"
            ;;
    esac
}

top_processes() {
    # No command arguments: a process argv can contain credentials.
    ps -eo pid=,ppid=,rss=,comm= --sort=-rss 2>/dev/null |
        awk 'NR <= 8 { if (NR > 1) printf ","; printf "%s:%s:%s:%s", $1, $2, $3, $4 }'
}

{
    printf '%s' "$(date -Is)"
    sample api jarvis-api.service
    sample runtime jarvis-runtime.service
    sample user user.slice
    printf ' top_rss_kib=%s' "$(top_processes)"
    printf '\n'
} >> "$LOG_FILE"
