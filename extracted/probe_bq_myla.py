# -*- coding: utf-8 -*-
"""探测保全系统「我的保全」列表：用 Playwright APIRequestContext（无 CORS 限制）。
流程: layy授权头 -> POST oauth/code -> baoquan getauthorization -> myla 列表。"""
import json
import os
import sys
import time

base_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, base_dir)
sys.path.insert(0, os.path.join(base_dir, 'src'))

import test_filing_flow as tff
from playwright.sync_api import sync_playwright

LIST_URL = 'https://zxfw.court.gov.cn/zxfw/#/pagesWsla/pc/list/index'
API = '/yzw/yzw-zxfw-lafw/api/v3/layy'

tff.prepare_login_state()
auth = {}
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    ctx = browser.new_context(storage_state=tff.STATE_PATH, viewport={'width': 1600, 'height': 950})
    page = ctx.new_page()
    page.on('request', lambda r: auth.setdefault('authorization', r.headers['authorization'])
            if f'{API}?' in r.url and 'authorization' in r.headers else None)
    page.goto(LIST_URL, wait_until='domcontentloaded')
    for i in range(8):
        time.sleep(5)
        if auth:
            break
        if i == 3:
            page.reload(wait_until='domcontentloaded')
    if not auth:
        print('未获取到授权头')
        sys.exit(2)
    print('zxfw 授权头已获取')

    req = ctx.request
    # 1. OAuth code
    r1 = req.post('https://zxfw.court.gov.cn/yzw/yzw-zxfw-yhfw/api/v1/oauth/code',
                  headers={'authorization': auth['authorization']})
    b1 = r1.json()
    print('oauth/code:', r1.status, json.dumps(b1, ensure_ascii=False)[:200])
    d1 = b1.get('data')
    code = d1 if isinstance(d1, str) else (d1 or {}).get('code')
    if not code:
        sys.exit(2)
    # 2. 换 token
    r2 = req.get(f'https://baoquan.court.gov.cn/wsbq/account/api/account/getauthorization'
                 f'?code={code}&type=yzw&state=200&time={int(time.time()*1000)}')
    b2 = r2.json()
    print('getauthorization:', r2.status, json.dumps(b2, ensure_ascii=False)[:200])
    d2 = b2.get('data')
    token = d2 if isinstance(d2, str) else (d2 or {}).get('token') or (d2 or {}).get('authorization')
    if not token:
        sys.exit(2)
    # 3. 我的保全列表
    r3 = req.get(f'https://baoquan.court.gov.cn/wsbq/ssbq/api/bqyzw/myla'
                 f'?time={int(time.time()*1000)}&rows=50&page=1&selectValue=sqrxm&searchValue=&ly=1',
                 headers={'token': token})
    b3 = r3.json()
    rows = b3.get('rows') or []
    print(f"myla: status={r3.status} total={b3.get('total')} rows={len(rows)}")
    if rows:
        print('字段:', list(rows[0].keys()))
        print('首条:', json.dumps(rows[0], ensure_ascii=False)[:600])
        print('--- 全部记录 ---')
        for it in rows:
            print(' ', json.dumps({k: it.get(k) for k in ('ajmc', 'fymc', 'bqzt', 'zt', 'sqrxm', 'sqsj', 'cjsj', 'ah', 'sqbh', 'id') if k in it}, ensure_ascii=False)[:300])
    browser.close()
