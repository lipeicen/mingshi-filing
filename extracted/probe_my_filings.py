# -*- coding: utf-8 -*-
"""探测 zxfw.court.gov.cn 登录后「我的立案」列表页：
- 复用 test_filing_flow 的登录态（storage_state，失效则自动重新登录）
- 记录所有 XHR/fetch JSON 响应（找列表接口）
- 截图 + dump 页面文本/URL，定位「我的立案」入口与状态字段
输出 extracted/results/probe_my_filings/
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

captured = []  # {'url','status','body'}


def on_response(resp):
    try:
        rt = resp.request.resource_type
        if rt not in ('xhr', 'fetch'):
            return
        url = resp.url
        if not any(k in url for k in ('zxfw', 'court.gov.cn')):
            return
        body = ''
        try:
            body = resp.text()[:20000]
        except Exception:
            pass
        captured.append({'url': url, 'status': resp.status, 'body': body})
        print(f'  [XHR] {resp.status} {url[:120]}')
    except Exception:
        pass


def dump(page, name):
    try:
        page.screenshot(path=str(OUT_DIR / f'{name}.png'), full_page=False, timeout=8000)
    except Exception as e:
        print(f'  截图失败: {e}')
    try:
        (OUT_DIR / f'{name}.html').write_text(page.content(), encoding='utf-8')
    except Exception:
        pass
    try:
        text = page.evaluate('() => document.body ? document.body.innerText : ""')
        (OUT_DIR / f'{name}.txt').write_text(text, encoding='utf-8')
        print(f'  [{name}] url={page.url}')
        print(f'  [{name}] 文本前600字: {text[:600]}')
    except Exception as e:
        print(f'  dump文本失败: {e}')


def main():
    tff.prepare_login_state()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        ctx = browser.new_context(storage_state=tff.STATE_PATH,
                                  viewport={'width': 1600, 'height': 950})
        page = ctx.new_page()
        page.on('response', on_response)

        # 1) 登录后首页
        page.goto('https://zxfw.court.gov.cn/zxfw/#/pages/index/index',
                  wait_until='domcontentloaded')
        time.sleep(5)
        dump(page, '01_home')

        # 2) 找「我的立案」入口并点击（可能在首页菜单，也可能要先进在线立案子系统）
        found = page.evaluate("""() => {
            const els = [...document.querySelectorAll('*')].filter(e =>
                e.children.length === 0 && e.offsetParent &&
                (e.textContent || '').trim().includes('我的立案'));
            return els.map(e => ({tag: e.tagName, text: e.textContent.trim().slice(0, 40)}));
        }""")
        print(f'首页「我的立案」元素: {found}')

        clicked = False
        if found:
            try:
                page.get_by_text('我的立案', exact=False).first.click()
                clicked = True
                time.sleep(5)
            except Exception as e:
                print(f'点击我的立案失败: {e}')

        # 可能弹出新窗口
        for pg in ctx.pages:
            if pg != page:
                print(f'新窗口: {pg.url}')
                pg.on('response', on_response)
                time.sleep(3)
                dump(pg, '02_popup')

        dump(page, '02_after_click')

        # 3) 如果没入口，尝试常见路由猜测
        if not clicked:
            candidates = [
                'https://zxfw.court.gov.cn/zxfw/#/pages/case/list',
                'https://zxfw.court.gov.cn/zxfw/index.html#/pagesWsla/common/wsla/index',
            ]
            for i, url in enumerate(candidates):
                try:
                    page.goto(url, wait_until='domcontentloaded')
                    time.sleep(5)
                    dump(page, f'03_guess_{i}')
                except Exception as e:
                    print(f'访问 {url} 失败: {e}')

        # 4) 保存抓包结果
        (OUT_DIR / 'xhr.json').write_text(
            json.dumps(captured, ensure_ascii=False, indent=1), encoding='utf-8')
        print(f'\n共捕获 {len(captured)} 个XHR，已保存到 {OUT_DIR}')

        # 保留会话
        try:
            ctx.storage_state(path=tff.STATE_PATH)
        except Exception:
            pass
        time.sleep(2)
        browser.close()


if __name__ == '__main__':
    main()
