# -*- coding: utf-8 -*-
"""验证「我的立案」列表翻页抓取：用小页大小（limit=10）翻页拉取，确认总数与去重。"""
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

    hdr = json.dumps(auth)
    seen = {}
    for page_no in (1, 2, 3):
        r = page.evaluate(f"""async () => {{
            const r = await fetch('{API}?cxtj=&kssj=&jssj=&zt=&limit=10&page={page_no}&ajlb=sp&sfid=&sqrsf=',
                                  {{headers: {hdr}}});
            return await r.json();
        }}""")
        data = (r or {}).get('data') or []
        new = 0
        for it in data:
            if it['id'] not in seen:
                seen[it['id']] = it
                new += 1
        print(f'第{page_no}页: {len(data)} 条，其中新增 {new} 条')
        if not data:
            break
    print(f'翻页合计去重后: {len(seen)} 条')
    for it in seen.values():
        print(f"  {it.get('cajlx','')} | {it.get('fymc','')} | {it.get('laay','')} | zt={it.get('zt')}")
    browser.close()
