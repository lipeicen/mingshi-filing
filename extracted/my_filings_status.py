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
AJLB_LIST = ['sp', 'zx', 'pc', 'tj']  # 审判/执行/破产/调解；保全是独立子系统（见 fetch_preserves）

# 保全状态码表（codetype=206000）
BQT_TEXT = {
    '1': '待提交', '2': '待审核', '13': '审核退回', '6': '审核不通过',
    '3': '待交费', '4': '待出函', '5': '已出函', '7': '已撤销',
    '11': '变更待审核', '12': '变更后待出函', '8': '退保中', '9': '已退保',
}
# 保全类别/类型（前端 typeBqlb/typeBqlx）
BQLB_TEXT = {'1': '诉前保全', '2': '诉讼保全', '3': '仲裁保全', '4': '执行前保全'}
BQLX_TEXT = {'1': '财产保全', '2': '证据保全', '3': '行为保全'}

BQ_OAUTH_CODE_URL = 'https://zxfw.court.gov.cn/yzw/yzw-zxfw-yhfw/api/v1/oauth/code'
BQ_AUTH_URL = 'https://baoquan.court.gov.cn/wsbq/account/api/account/getauthorization'
BQ_MYLA_URL = 'https://baoquan.court.gov.cn/wsbq/ssbq/api/bqyzw/myla'


def fetch_preserves(ctx, zxfw_auth):
    """抓取「我的立案-保全」列表（baoquan 子系统）。
    流程: POST oauth/code -> getauthorization 换 JWT -> myla 翻页（Bearer 头）。"""
    req = ctx.request
    try:
        b1 = req.post(BQ_OAUTH_CODE_URL, headers={'authorization': zxfw_auth}).json()
        code = (b1 or {}).get('data')
        if not code:
            print('保全: oauth/code 未返回 code:', str(b1)[:150])
            return []
        b2 = req.get(f'{BQ_AUTH_URL}?code={code}&type=yzw&state=200&time={int(time.time()*1000)}').json()
        jwt_token = ((b2 or {}).get('data') or {}).get('token')
        if not jwt_token:
            print('保全: getauthorization 未返回 token:', str(b2)[:150])
            return []
    except Exception as e:
        print('保全: 换 token 失败:', e)
        return []

    items = []
    page_no = 1
    while True:
        try:
            r = req.get(f'{BQ_MYLA_URL}?time={int(time.time()*1000)}&rows=50&page={page_no}'
                        f'&selectValue=&searchValue=&ly=', headers={'Bearer': jwt_token})
            body = r.json()
        except Exception as e:
            print(f'保全: myla page={page_no} 异常: {e}')
            break
        lst = ((body or {}).get('data') or {}).get('list') or []
        for it in lst:
            zt = str(it.get('cBqzt') or '')
            bqlb = str(it.get('cBqlb') or '')
            bqlx = str(it.get('cBqlx') or '')
            items.append({
                'platform_id': it.get('cId'),
                'sqbh': it.get('cSqbh') or '',
                'fymc': it.get('cSqdyfymc') or '',
                'sqrxm': it.get('cSqrxm') or '',
                'dsrxm': it.get('cDsrxm') or '',
                'bqlb': bqlb,
                'bqlb_text': BQLB_TEXT.get(bqlb, bqlb),
                'bqlx': bqlx,
                'bqlx_text': BQLX_TEXT.get(bqlx, bqlx),
                'bqje': it.get('nSqbqje'),
                'bqah': it.get('cBqah') or '',
                'cjsj': it.get('dtCreatetime') or '',
                'larq': it.get('dtLarq') or '',
                'zt': zt,
                'zt_text': BQT_TEXT.get(zt, zt),
                'shyj': it.get('cShyj') or '',
            })
        if len(lst) < 50:
            break
        page_no += 1
        time.sleep(0.5)
    return items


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
            preserve_items = fetch_preserves(ctx, auth_header['authorization'])
        except Exception as e:
            print(f'保全列表抓取失败（不影响立案列表）: {e}')
            preserve_items = []
        print(f'保全列表: {len(preserve_items)} 条')

        try:
            ctx.storage_state(path=tff.STATE_PATH)
        except Exception:
            pass
        browser.close()

    result = {'ok': True, 'fetched_at': time.strftime('%Y-%m-%d %H:%M:%S'),
              'total': len(items), 'items': items,
              'preserve_total': len(preserve_items), 'preserve_items': preserve_items}
    json.dump(result, open(out_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'OK total={len(items)} -> {out_path}')


if __name__ == '__main__':
    main()
