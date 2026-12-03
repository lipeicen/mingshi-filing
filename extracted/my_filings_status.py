# -*- coding: utf-8 -*-
"""抓取 zxfw.court.gov.cn「我的立案」列表并输出 JSON。
用法: python my_filings_status.py --out results/my_filings.json
- 复用 test_filing_flow 的登录态（失效自动重新登录，headed）
- 列表接口: GET /yzw/yzw-zxfw-lafw/api/v3/layy（authorization 头 = 页面 JWT）
- 遍历 审判sp/执行zx/破产pc/调解tj 四个类别，全部分页
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

base_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, base_dir)
sys.path.insert(0, os.path.join(base_dir, 'src'))

import test_filing_flow as tff
from playwright.sync_api import sync_playwright

LIST_URL = 'https://zxfw.court.gov.cn/zxfw/#/pagesWsla/pc/list/index'
API = '/yzw/yzw-zxfw-lafw/api/v3/layy'

ZT_TEXT = {
    '11800007-100': '待提交', '11800007-255': '撤回中', '11800007-1': '待审核',
    '11800007-2': '审核通过', '11800007-3': '审核不通过', '11800007-4': '已立案',
    '11800007-5': '不予立案', '11800007-6': '待补充材料', '11800007-500': '提交失败',
    '11800007-101': '申请失效', '11800007-31': '待补正',
}
AJLB_LIST = ['sp', 'zx', 'pc', 'tj']  # 保全/信访是独立子系统，不在此接口


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True, help='结果 JSON 输出路径')
    args = ap.parse_args()
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    tff.prepare_login_state()

    auth_header = {}
    items = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(storage_state=tff.STATE_PATH,
                                  viewport={'width': 1600, 'height': 950})
        page = ctx.new_page()

        def on_request(req):
            if f'{API}?' in req.url and not auth_header:
                h = req.headers.get('authorization')
                if h:
                    auth_header['authorization'] = h

        page.on('request', on_request)
        page.goto(LIST_URL, wait_until='domcontentloaded')
        time.sleep(6)

        if not auth_header:
            # 列表接口未触发（可能会话失效被踢回登录页），刷新重试一次
            page.reload(wait_until='domcontentloaded')
            time.sleep(6)
        if not auth_header:
            json.dump({'ok': False, 'error': '未能获取平台授权头（登录态可能失效）'},
                      open(out_path, 'w', encoding='utf-8'), ensure_ascii=False)
            print('ERROR: no authorization header captured')
            browser.close()
            sys.exit(2)

        hdr = json.dumps(auth_header)
        for ajlb in AJLB_LIST:
            page_no = 1
            while True:
                r = page.evaluate(f"""async () => {{
                    const r = await fetch('{API}?cxtj=&kssj=&jssj=&zt=&limit=50&page={page_no}&ajlb={ajlb}&sfid=&sqrsf=',
                                          {{headers: {hdr}}});
                    return await r.json();
                }}""")
                if not isinstance(r, dict) or r.get('code') != 200:
                    print(f'ajlb={ajlb} page={page_no} 接口异常: {str(r)[:200]}')
                    break
                data = r.get('data') or []
                for it in data:
                    items.append({
                        'platform_id': it.get('id'),
                        'ajlb': ajlb,
                        'ajmc': it.get('ajmc') or '',
                        'cajlx': it.get('cajlx') or '',
                        'fymc': it.get('fymc') or '',
                        'laay': it.get('laay') or '',
                        'dsrMc': it.get('dsrMc') or '',
                        'tjsj': it.get('tjsj') or it.get('createTime') or '',
                        'zt': it.get('zt') or '',
                        'zt_text': ZT_TEXT.get(str(it.get('zt')), str(it.get('zt') or '')),
                        'shyj': it.get('shyj') or '',
                    })
                if len(data) < 50:
                    break
                page_no += 1
                time.sleep(0.5)
            time.sleep(0.5)

        try:
            ctx.storage_state(path=tff.STATE_PATH)
        except Exception:
            pass
        browser.close()

    result = {'ok': True, 'fetched_at': time.strftime('%Y-%m-%d %H:%M:%S'),
              'total': len(items), 'items': items}
    json.dump(result, open(out_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'OK total={len(items)} -> {out_path}')


if __name__ == '__main__':
    main()
