# -*- coding: utf-8 -*-
"""清理保全系统「我的保全」待提交草稿。
用法:
  python delete_bq_drafts.py --dry   # 演练，只列出不删除
  python delete_bq_drafts.py         # 实际删除（仅 cBqzt=1 待提交）
接口: DELETE /wsbq/ssbq/api/ssbq/jc/delete?id=<cId>（Bearer 头）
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
BQ_BASE = 'https://baoquan.court.gov.cn/wsbq'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry', action='store_true', help='演练模式，只列出不删除')
    ap.add_argument('--all-status', action='store_true', help='删除全部状态（默认只删待提交草稿）')
    args = ap.parse_args()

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

        req = ctx.request
        r1 = req.post('https://zxfw.court.gov.cn/yzw/yzw-zxfw-yhfw/api/v1/oauth/code',
                      headers={'authorization': auth['authorization']})
        try:
            code = (r1.json() or {}).get('data')
        except Exception:
            code = None
        if not code:
            print(f'oauth/code 失败: {r1.status} {r1.text()[:150]}')
            sys.exit(2)
        r2 = req.get(f'{BQ_BASE}/account/api/account/getauthorization'
                     f'?code={code}&type=yzw&state=200&time={int(time.time()*1000)}')
        try:
            jwt_token = ((r2.json() or {}).get('data') or {}).get('token')
        except Exception:
            jwt_token = None
        if not jwt_token:
            print(f'getauthorization 失败: {r2.status} {r2.text()[:150]}')
            sys.exit(2)
        H = {'Bearer': jwt_token}

        # 拉全部保全记录
        items = []
        page_no = 1
        while True:
            r = req.get(f'{BQ_BASE}/ssbq/api/bqyzw/myla?time={int(time.time()*1000)}'
                        f'&rows=50&page={page_no}&selectValue=&searchValue=&ly=', headers=H)
            lst = ((r.json() or {}).get('data') or {}).get('list') or []
            items.extend(lst)
            if len(lst) < 50:
                break
            page_no += 1

        targets = [it for it in items if args.all_status or str(it.get('cBqzt')) == '1']
        print(f'平台保全记录共 {len(items)} 条，待删除 {len(targets)} 条'
              f'（{"全部状态" if args.all_status else "仅待提交"}）:')
        for it in targets:
            print(f"  cId={it.get('cId')} | {it.get('cSqdyfymc')} | {it.get('cSqrxm')} vs "
                  f"{it.get('cDsrxm')} | {it.get('nSqbqje')} | cBqzt={it.get('cBqzt')}")

        if args.dry:
            print('（演练模式，未删除）')
            browser.close()
            return

        ok = fail = 0
        for it in targets:
            cid = it.get('cId')
            try:
                r = req.delete(f'{BQ_BASE}/ssbq/api/bqsq/logic?time={int(time.time()*1000)}&id={cid}',
                               headers=H)
                body = r.json()
                if r.status == 200 and (body or {}).get('code') in (200, 204):
                    ok += 1
                    print(f'  已删除 {cid}')
                else:
                    fail += 1
                    print(f'  删除失败 {cid}: {r.status} {str(body)[:120]}')
            except Exception as e:
                fail += 1
                print(f'  删除异常 {cid}: {e}')
            time.sleep(0.3)
        print(f'完成: 成功 {ok}，失败 {fail}')
        browser.close()


if __name__ == '__main__':
    main()
