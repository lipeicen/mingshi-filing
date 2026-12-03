# -*- coding: utf-8 -*-
"""删除平台「我的立案」中的草稿（待提交）记录。
用法: python delete_platform_drafts.py [--all]
- 默认只删 zt=11800007-100（待提交/草稿）；--all 则连撤回中/提交失败一起删
- 删除接口: DELETE /yzw/yzw-zxfw-lafw/api/v3/layy/{id}
"""
import argparse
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

DELETABLE = {'11800007-100'}  # 待提交（草稿）
EXTRA = {'11800007-255', '11800007-500'}  # --all 时追加：撤回中/提交失败


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--all', action='store_true', help='连撤回中/提交失败一起删')
    ap.add_argument('--dry', action='store_true', help='只列出，不实际删除')
    args = ap.parse_args()
    targets = DELETABLE | (EXTRA if args.all else set())

    tff.prepare_login_state()
    auth = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(storage_state=tff.STATE_PATH,
                                  viewport={'width': 1600, 'height': 950})
        page = ctx.new_page()
        page.on('request', lambda r: auth.setdefault('authorization', r.headers['authorization'])
                if f'{API}?' in r.url and 'authorization' in r.headers else None)
        page.goto(LIST_URL, wait_until='domcontentloaded')
        # 等待列表接口真实发出（拿到 authorization 头），最多 40 秒，必要时刷新一次
        for i in range(8):
            time.sleep(5)
            if auth:
                break
            if i == 3:
                page.reload(wait_until='domcontentloaded')
        if not auth:
            print('未获取到授权头，登录态可能失效')
            browser.close()
            sys.exit(2)

        hdr = json.dumps(auth)
        # 拉全部列表（各类别）
        items = []
        for ajlb in ['sp', 'zx', 'pc', 'tj']:
            r = page.evaluate(f"""async () => {{
                const r = await fetch('{API}?cxtj=&kssj=&jssj=&zt=&limit=50&page=1&ajlb={ajlb}&sfid=&sqrsf=',
                                      {{headers: {hdr}}});
                return await r.json();
            }}""")
            if isinstance(r, dict) and r.get('code') == 200:
                items += (r.get('data') or [])

        drafts = [it for it in items if str(it.get('zt')) in targets]
        print(f'平台共 {len(items)} 条记录，其中可删除草稿 {len(drafts)} 条:')
        for it in drafts:
            print(f"  id={it['id']} | {it.get('cajlx', '')} | {it.get('fymc', '')} | "
                  f"{it.get('laay', '')} | {it.get('tjsj', '')}")

        if args.dry or not drafts:
            print('（演练模式，未删除）' if args.dry else '没有需要删除的草稿')
            browser.close()
            return

        ok = fail = 0
        for it in drafts:
            r = page.evaluate(f"""async () => {{
                const r = await fetch('{API}/{it["id"]}', {{method: 'DELETE', headers: {hdr}}});
                return await r.json();
            }}""")
            if isinstance(r, dict) and r.get('code') == 200:
                ok += 1
                print(f"  已删除 {it['id']} ({it.get('fymc', '')})")
            else:
                fail += 1
                print(f"  删除失败 {it['id']}: {str(r)[:120]}")
            time.sleep(0.5)
        print(f'完成：删除 {ok} 条，失败 {fail} 条')
        try:
            ctx.storage_state(path=tff.STATE_PATH)
        except Exception:
            pass
        browser.close()


if __name__ == '__main__':
    main()
