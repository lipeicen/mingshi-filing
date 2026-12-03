# -*- coding: utf-8 -*-
"""探测「我的立案」列表接口字段结构：
- 打开列表页（会真实调用 layy 接口），抓取请求头（token 如何携带）
- 复刻请求头，用 page.evaluate fetch 遍历 ajlb（调解/保全/审判/执行/破产/信访）找非空列表
输出 extracted/results/probe_my_filings/probe2.json
"""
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

OUT_DIR = Path(base_dir) / 'results' / 'probe_my_filings'
OUT_DIR.mkdir(parents=True, exist_ok=True)

req_headers = {}
resp_samples = {}


def on_request(req):
    if '/api/v3/layy?' in req.url:
        req_headers.update(req.headers)
        print(f'  捕获列表请求头: { {k: v[:30] for k, v in req.headers.items() if k.lower() not in ("cookie","user-agent","referer")} }')


def on_response(resp):
    if '/api/v3/layy' in resp.url and resp.request.resource_type in ('xhr', 'fetch'):
        try:
            resp_samples[resp.url[:80]] = resp.text()[:3000]
        except Exception:
            pass


AJLB_TABS = {'调解': 'tj', '保全': 'bq', '审判': 'sp', '执行': 'zx', '破产': 'pc', '信访': 'xf'}


def main():
    tff.prepare_login_state()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(storage_state=tff.STATE_PATH,
                                  viewport={'width': 1600, 'height': 950})
        page = ctx.new_page()
        page.on('request', on_request)
        page.on('response', on_response)

        page.goto('https://zxfw.court.gov.cn/zxfw/#/pagesWsla/pc/list/index',
                  wait_until='domcontentloaded')
        time.sleep(6)

        # 页面上点击各 tab，抓各自 ajlb 的真实参数与响应
        for tab in AJLB_TABS:
            try:
                page.get_by_text(tab, exact=True).first.click()
                time.sleep(3)
                txt = page.evaluate('() => document.body.innerText')
                import re
                m = re.search(r'共\s*(\d+)\s*条', txt)
                print(f'  tab[{tab}] 共{m.group(1) if m else "?"}条')
            except Exception as e:
                print(f'  tab[{tab}] 点击失败: {e}')

        out = {'headers': req_headers, 'samples': resp_samples}

        # 用捕获到的头复刻 fetch，枚举 ajlb 参数值
        if req_headers:
            hdr_json = json.dumps({k: v for k, v in req_headers.items()
                                   if k.lower() not in ('cookie', 'content-length', 'host', 'referer')},
                                  ensure_ascii=False)
            fetch_out = page.evaluate(f"""async () => {{
                const headers = {hdr_json};
                const results = {{}};
                for (const ajlb of ['tj','bq','sp','zx','pc','xf','']) {{
                    try {{
                        const url = '/yzw/yzw-zxfw-lafw/api/v3/layy?cxtj=&kssj=&jssj=&zt=&limit=10&page=1&ajlb=' + ajlb + '&sfid=&sqrsf=';
                        const r = await fetch(url, {{headers}});
                        const j = await r.json();
                        results[ajlb || '(空)'] = j;
                    }} catch (e) {{ results[ajlb] = 'ERR ' + e; }}
                }}
                return results;
            }}""")
            out['fetch_all_ajlb'] = fetch_out
            for k, v in fetch_out.items():
                n = len(v.get('data', [])) if isinstance(v, dict) and isinstance(v.get('data'), list) else v
                print(f'  ajlb={k}: {n if isinstance(n, int) else n}')

        (OUT_DIR / 'probe2.json').write_text(
            json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
        print(f'已保存: {OUT_DIR / "probe2.json"}')
        try:
            ctx.storage_state(path=tff.STATE_PATH)
        except Exception:
            pass
        browser.close()


if __name__ == '__main__':
    main()
