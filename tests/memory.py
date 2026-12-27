# SPDX-License-Identifier: GPL-3.0-or-later
"""Shows where memory goes in a running guest. Used while tuning."""

REPORT = r'''
echo "== free"; free -m
echo "== meminfo"; grep -E '^(MemTotal|MemFree|MemAvailable|Buffers|Cached|SwapCached|Active\(anon\)|Inactive\(anon\)|Active\(file\)|Inactive\(file\)|Unevictable|Mlocked|AnonPages|Mapped|Shmem|KReclaimable|Slab|SReclaimable|SUnreclaim|KernelStack|PageTables|Percpu|Zswap|VmallocUsed|DirectMap)' /proc/meminfo
echo "== tmpfs"; df -m -t tmpfs -t devtmpfs --output=used,target | sort -rn | head -8
echo "== biggest processes (PSS MB)"
for p in /proc/[0-9]*; do
  [ -r $p/smaps_rollup ] || continue
  pss=$(awk '/^Pss:/{print $2}' $p/smaps_rollup 2>/dev/null); [ -n "$pss" ] || continue
  anon=$(awk '/^Pss_Anon:/{print $2}' $p/smaps_rollup)
  echo "$((pss/1024)) $((anon/1024)) $(tr '\0' ' ' <$p/cmdline | cut -c1-90)"
done | sort -rn | awk 'BEGIN{print "pss anon command"} {t+=$1; a+=$2} NR<=28 {print} END {print "total", t, "anon", a}'
echo "== slab"; slabtop -o -s c 2>/dev/null | sed -n 6,18p
echo "== modules"; lsmod | awk 'NR>1{t+=$2} END {print NR-1, "modules", t/1048576, "MB"}'; lsmod | sort -k2 -rn | head -12
'''
