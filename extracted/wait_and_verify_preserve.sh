#!/bin/bash
# 等待保全运行完成 -> 平台状态同步 -> 报告保全草稿是否出现在我的立案
cd /e/KimiData/kimi/tasks/2026-11-19/16-54-35-bab4497e
RUN_ID=bq_20261203_155916_88be4d
LOG=extracted/run_chain_${RUN_ID}.log
exec > "$LOG" 2>&1

login() {
  curl -s -X POST http://localhost:8100/api/auth/login -H "Content-Type: application/json" \
    -d '{"username":"admin","password":"admin123"}' | python -c "import sys,json; print(json.load(sys.stdin)['token'])"
}

echo "=== [$(date '+%H:%M:%S')] 等待保全运行 $RUN_ID 完成 ==="
while true; do
  TOKEN=$(login)
  RES=$(curl -s http://localhost:8100/api/filing/runs/$RUN_ID -H "Authorization: Bearer $TOKEN")
  STATUS=$(echo "$RES" | python -c "import sys,json; print(json.load(sys.stdin)['status'])" 2>/dev/null)
  echo "[$(date '+%H:%M:%S')] status=$STATUS"
  if [ "$STATUS" != "running" ] && [ -n "$STATUS" ]; then break; fi
  sleep 60
done
echo "$RES" | python -c "
import sys, json
r = json.load(sys.stdin)
for c in r.get('cases', []): print(' ', c['case_no'], c['status'], c.get('message') or '')
"

echo "=== [$(date '+%H:%M:%S')] 触发平台状态同步 ==="
TOKEN=$(login)
curl -s -X POST http://localhost:8100/api/cases/refresh-platform-status -H "Authorization: Bearer $TOKEN"
echo
for i in $(seq 1 20); do
  sleep 15
  TOKEN=$(login)
  R=$(curl -s http://localhost:8100/api/cases/platform-status -H "Authorization: Bearer $TOKEN")
  RUNNING=$(echo "$R" | python -c "import sys,json; print(json.load(sys.stdin).get('running'))" 2>/dev/null)
  echo "[$(date '+%H:%M:%S')] sync running=$RUNNING"
  if [ "$RUNNING" = "False" ]; then
    echo "$R" | python -c "
import sys, json
d = json.load(sys.stdin)
last = d.get('last') or {}
print('platform_total =', last.get('platform_total'), '| matched =', last.get('matched'))
items = last.get('items') or []
print('--- 各类别统计 ---')
from collections import Counter
print(Counter([it.get('cajlx') for it in items]))
print('--- 全部记录 ---')
for it in items:
    print(' ', it.get('cajlx'), '|', it.get('fymc'), '|', it.get('laay'), '|', it.get('zt'), '|', (it.get('ajmc') or '(无名称)'))
"
    break
  fi
done
echo "=== [$(date '+%H:%M:%S')] 完成 ==="
