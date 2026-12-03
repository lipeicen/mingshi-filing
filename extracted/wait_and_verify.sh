#!/bin/bash
# 等待15案运行完成 -> 翻页验证 -> 触发平台状态同步
cd /e/KimiData/kimi/tasks/2026-11-19/16-54-35-bab4497e
RUN_ID=${1:-20261203_143939_49d110}
LOG=extracted/run_chain_${RUN_ID}.log
exec > "$LOG" 2>&1

login() {
  curl -s -X POST http://localhost:8100/api/auth/login -H "Content-Type: application/json" \
    -d '{"username":"admin","password":"admin123"}' | python -c "import sys,json; print(json.load(sys.stdin)['token'])"
}

echo "=== [$(date '+%H:%M:%S')] 开始等待运行 $RUN_ID 完成 ==="
while true; do
  TOKEN=$(login)
  RES=$(curl -s http://localhost:8100/api/filing/runs/$RUN_ID -H "Authorization: Bearer $TOKEN")
  STATUS=$(echo "$RES" | python -c "import sys,json; r=json.load(sys.stdin); print(r['status'])")
  DONE=$(echo "$RES" | python -c "import sys,json; r=json.load(sys.stdin); print(len(r.get('cases',[])))" 2>/dev/null)
  echo "[$(date '+%H:%M:%S')] status=$STATUS done=$DONE/15"
  if [ "$STATUS" != "running" ]; then break; fi
  sleep 120
done

echo "=== [$(date '+%H:%M:%S')] 运行结束 status=$STATUS ==="
echo "$RES" | python -c "
import sys, json
r = json.load(sys.stdin)
for c in r.get('cases', []): print(' ', c['case_no'], c['status'])
"

echo "=== [$(date '+%H:%M:%S')] 开始翻页验证 probe_pagination.py ==="
cd extracted && python -u probe_pagination.py
cd ..

echo "=== [$(date '+%H:%M:%S')] 触发平台状态同步 ==="
TOKEN=$(login)
curl -s -X POST http://localhost:8100/api/cases/refresh-platform-status -H "Authorization: Bearer $TOKEN"
echo
for i in $(seq 1 30); do
  sleep 20
  TOKEN=$(login)
  R=$(curl -s http://localhost:8100/api/cases/platform-status -H "Authorization: Bearer $TOKEN")
  RUNNING=$(echo "$R" | python -c "import sys,json; print(json.load(sys.stdin).get('running'))" 2>/dev/null)
  echo "[$(date '+%H:%M:%S')] sync running=$RUNNING"
  if [ "$RUNNING" = "False" ]; then
    echo "$R" | python -c "
import sys, json
d = json.load(sys.stdin)
last = d.get('last') or {}
print('platform_total =', last.get('platform_total'), '| matched =', last.get('matched'), '| status_changed =', last.get('status_changed'))
for it in (last.get('items') or [])[:20]:
    print(' ', it.get('fymc'), it.get('zt'), (it.get('ajmc') or '(无名称)'))
"
    break
  fi
done
echo "=== [$(date '+%H:%M:%S')] 全部完成 ==="
