# -*- coding: utf-8 -*-
"""生成 4 套模拟立案案件 + 4 套模拟保全案件（含真实材料文件）并入库。
- 材料文件: PDF 用 reportlab 生成（真实当事人/诉请/事实内容），身份证明用 PIL 生成 PNG
- 立案: cases + case_files + agents，文件在 documents/uploads/filing/<案号>/
- 保全: preserve_cases + preserve_property_clues + preserve_agents + preserve_case_files，
        文件在 documents/uploads/preserve/<案号>/<类别>/
- 幂等：同案号先删后插
"""
import os
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
DOC_ROOT = BASE / 'documents' / 'uploads'
FONT = r'E:\KimiData\daimon-share\daimon\runtime\python\fonts\NotoSansSC-Regular.ttf'

import pymysql
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from PIL import Image, ImageDraw, ImageFont

pdfmetrics.registerFont(TTFont('NotoSC', FONT))

DB = dict(host='127.0.0.1', port=3306, user='root', password='lijiayu123',
          database='court_filing_civil', charset='utf8mb4',
          cursorclass=pymysql.cursors.DictCursor)


def make_pdf(path: Path, title: str, lines: list[str]):
    path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    c.setFont('NotoSC', 18)
    c.drawCentredString(w / 2, h - 80, title)
    c.setFont('NotoSC', 11)
    y = h - 130
    for line in lines:
        for i in range(0, len(line), 42):
            c.drawString(60, y, line[i:i + 42])
            y -= 20
            if y < 60:
                c.showPage()
                c.setFont('NotoSC', 11)
                y = h - 60
        y -= 6
    c.showPage()
    c.save()


def make_id_png(path: Path, name: str, idno: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new('RGB', (640, 400), '#e8f0e8')
    d = ImageDraw.Draw(img)
    f1 = ImageFont.truetype(FONT, 28)
    f2 = ImageFont.truetype(FONT, 22)
    d.rectangle([8, 8, 632, 392], outline='#3a7d3a', width=3)
    d.text((30, 30), '居民身份证（模拟测试用）', font=f1, fill='#1a1a1a')
    d.text((30, 110), f'姓名  {name}', font=f2, fill='#1a1a1a')
    d.text((30, 160), f'公民身份号码  {idno}', font=f2, fill='#1a1a1a')
    d.text((30, 250), '签发机关  北京市公安局海淀分局（模拟）', font=f2, fill='#555555')
    d.text((30, 300), '有效期限  2020.01.01-2040.01.01', font=f2, fill='#555555')
    img.save(path)


def make_license_png(path: Path, name: str, uscc: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new('RGB', (760, 520), '#fdf6e8')
    d = ImageDraw.Draw(img)
    f1 = ImageFont.truetype(FONT, 34)
    f2 = ImageFont.truetype(FONT, 22)
    d.rectangle([10, 10, 750, 510], outline='#b8860b', width=4)
    d.text((260, 45), '营业执照（模拟测试用）', font=f1, fill='#8b0000')
    d.text((50, 140), f'名　　称  {name}', font=f2, fill='#1a1a1a')
    d.text((50, 200), '类　　型  有限责任公司', font=f2, fill='#1a1a1a')
    d.text((50, 260), f'统一社会信用代码  {uscc}', font=f2, fill='#1a1a1a')
    d.text((50, 320), '登记机关  市场监督管理局（模拟）', font=f2, fill='#555555')
    img.save(path)


# ============ 4 套立案案件 ============
FILING_CASES = [
    {
        'case_no': 'TEST-2026-S01', 'case_type': '民事案件', 'court_province': '北京',
        'court_name': '北京市海淀区人民法院', 'case_reason': '民间借贷纠纷',
        'claim_amount': 80000, 'submitter_type': '律师',
        'claim': '判令被告向原告偿还借款本金人民币80000元及自2025年1月1日起至实际清偿之日止按全国银行间同业拆借中心公布的一年期贷款市场报价利率计算的利息。',
        'facts': '2024年8月，被告以经营周转为由向原告借款80000元，双方签订借条约定2024年12月31日前归还。借款到期后原告多次催要，被告至今未归还任何款项。',
        'applicant': {'type': '自然人', 'name': '王建国', 'id': '110108198811220110',
                      'phone': '13801010001', 'address': '北京市海淀区知春路128号', 'gender': '男'},
        'respondent': {'type': '自然人', 'name': '李秀兰', 'id': '110105199207150326',
                       'phone': '13902020001', 'address': '北京市朝阳区望京西路45号', 'gender': '女'},
        'agents': [{'name': '周正律师', 'id': '110101198003154325', 'phone': '13703030001',
                    'license_no': '11101202010321098', 'law_firm': '北京京师律师事务所'}],
    },
    {
        'case_no': 'TEST-2026-S02', 'case_type': '民事案件', 'court_province': '广东',
        'court_name': '广州市天河区人民法院', 'case_reason': '买卖合同纠纷',
        'claim_amount': 486000, 'submitter_type': '律师',
        'claim': '判令被告支付货款486000元及逾期付款违约金（以486000元为基数，自2025年6月1日起按日万分之五计算至实际支付之日止）。',
        'facts': '2025年1月，原告与被告签订《电子产品购销合同》，约定原告向被告供应电子元器件一批，货款共计486000元，被告应于收货后30日内付清。原告已依约交付全部货物并经被告验收合格，被告至今未支付任何货款。',
        'applicant': {'type': '法人', 'name': '广州明诚贸易有限公司', 'uscc': '91440101MA9WXX2T3B',
                      'legal_person': '林志远', 'legal_title': '总经理', 'cert_no': '440104197805124419',
                      'phone': '02038100001', 'address': '广州市天河区珠江新城华夏路32号',
                      'reg_address': '广州市天河区'},
        'respondent': {'type': '法人', 'name': '深圳市恒达电子科技有限公司', 'uscc': '91440300MA5FYY8R6C',
                       'legal_person': '郑伟强', 'legal_title': '执行董事', 'cert_no': '440306198203097714',
                       'phone': '075526500002', 'address': '深圳市宝安区西乡街道宝源路168号',
                       'reg_address': '深圳市宝安区'},
        'agents': [{'name': '周正律师', 'id': '110101198003154325', 'phone': '13703030001',
                    'license_no': '11101202010321098', 'law_firm': '北京京师律师事务所'}],
    },
    {
        'case_no': 'TEST-2026-S03', 'case_type': '民事案件', 'court_province': '上海',
        'court_name': '上海市浦东新区人民法院', 'case_reason': '房屋租赁合同纠纷',
        'claim_amount': 96000, 'submitter_type': '律师',
        'claim': '判令被告返还原告房屋押金24000元、赔偿装修损失72000元，共计96000元。',
        'facts': '2024年3月，原告与被告签订《房屋租赁合同》，承租被告管理的位于上海市浦东新区的商铺一间，租期三年。2025年9月，被告无正当理由单方解除合同并强制收回房屋，拒绝返还押金并拒绝对原告装修投入进行补偿。',
        'applicant': {'type': '自然人', 'name': '张伟民', 'id': '110106197909300533',
                      'phone': '13801020002', 'address': '上海市浦东新区张杨路500号', 'gender': '男'},
        'respondent': {'type': '法人', 'name': '上海安居物业管理有限公司', 'uscc': '91310115MA1K4Q5X8A',
                       'legal_person': '吴建华', 'legal_title': '总经理', 'cert_no': '310110197511063318',
                       'phone': '02158800003', 'address': '上海市浦东新区世纪大道1168号',
                       'reg_address': '上海市浦东新区'},
        'agents': [{'name': '周正律师', 'id': '110101198003154325', 'phone': '13703030001',
                    'license_no': '11101202010321098', 'law_firm': '北京京师律师事务所'}],
    },
    {
        'case_no': 'TEST-2026-S04', 'case_type': '民事案件', 'court_province': '广东',
        'court_name': '深圳市福田区人民法院', 'case_reason': '服务合同纠纷',
        'claim_amount': 260000, 'submitter_type': '律师',
        'claim': '判令被告支付技术服务费260000元及自2025年8月1日起至实际支付之日止按全国银行间同业拆借中心公布的一年期贷款市场报价利率计算的利息。',
        'facts': '2024年10月，原告与被告签订《数据分析技术服务合同》，约定原告为被告提供为期一年的数据分析服务，服务费共计260000元。原告已按约完成全部服务内容并经被告书面确认，被告以资金紧张为由拖延付款至今。',
        'applicant': {'type': '法人', 'name': '北京恒信数据服务有限公司', 'uscc': '91110105MA01XY7K3B',
                      'legal_person': '赵天宇', 'legal_title': '董事长', 'cert_no': '110105197602144416',
                      'phone': '01064800004', 'address': '北京市朝阳区望京东园四区13号',
                      'reg_address': '北京市朝阳区'},
        'respondent': {'type': '自然人', 'name': '周敏', 'id': '110103199011280214',
                       'phone': '13603030004', 'address': '深圳市福田区莲花街道景田路77号', 'gender': '女'},
        'agents': [{'name': '周正律师', 'id': '110101198003154325', 'phone': '13703030001',
                    'license_no': '11101202010321098', 'law_firm': '北京京师律师事务所'}],
    },
]


def insert_filing(cur, c: dict):
    folder = DOC_ROOT / 'filing' / c['case_no']
    ap, rp = c['applicant'], c['respondent']
    case_name = f"{ap['name']}诉{rp['name']}{c['case_reason']}"

    files = []  # (category, title, path)
    p = folder / f"民事起诉状-{c['case_no']}.pdf"
    make_pdf(p, '民 事 起 诉 状', [
        f"原告：{ap['name']}" + (f"（统一社会信用代码：{ap['uscc']}）" if ap['type'] == '法人' else f"（公民身份号码：{ap['id']}）"),
        f"住所地：{ap['address']}",
        f"被告：{rp['name']}" + (f"（统一社会信用代码：{rp['uscc']}）" if rp['type'] == '法人' else f"（公民身份号码：{rp['id']}）"),
        f"住所地：{rp['address']}",
        '', '诉讼请求：', c['claim'], '', '事实与理由：', c['facts'], '',
        '此致', c['court_name'], '', f"具状人：{ap['name']}", '2026年12月3日',
    ])
    files.append(('起诉状', '民事起诉状', p))

    if ap['type'] == '自然人':
        p = folder / f"原告身份证明-{ap['name']}.png"
        make_id_png(p, ap['name'], ap['id'])
        files.append(('身份证明', '原告身份证明', p))
    else:
        p = folder / f"原告营业执照-{ap['name']}.png"
        make_license_png(p, ap['name'], ap['uscc'])
        files.append(('身份证明', '原告营业执照', p))
        p = folder / f"法定代表人身份证明书-{c['case_no']}.pdf"
        make_pdf(p, '法定代表人身份证明书', [
            f"兹证明 {ap['legal_person']} 同志（公民身份号码：{ap['cert_no']}）在我单位担任 {ap['legal_title']} 职务，系我单位法定代表人。",
            '', f"单位名称：{ap['name']}", f"统一社会信用代码：{ap['uscc']}", '2026年12月3日',
        ])
        files.append(('身份证明', '法定代表人身份证明书', p))

    if rp['type'] == '自然人':
        p = folder / f"被告身份证明-{rp['name']}.png"
        make_id_png(p, rp['name'], rp['id'])
        files.append(('身份证明', '被告身份证明', p))
    else:
        p = folder / f"被告营业执照-{rp['name']}.png"
        make_license_png(p, rp['name'], rp['uscc'])
        files.append(('身份证明', '被告营业执照', p))

    p = folder / f"证据目录-{c['case_no']}.pdf"
    make_pdf(p, '证 据 目 录', [
        f'案由：{c["case_reason"]}', '',
        '证据一：合同/借条等书证，证明双方权利义务关系；',
        '证据二：付款凭证/交付凭证，证明原告已履行义务；',
        '证据三：催款记录（微信、短信、函件），证明原告多次催告；',
        '证据四：双方往来邮件及确认文件，证明被告认可欠款事实。',
    ])
    files.append(('证据', '证据目录', p))

    for ag in c['agents']:
        p = folder / f"授权委托书-{c['case_no']}.pdf"
        make_pdf(p, '授 权 委 托 书', [
            f"委托人：{ap['name']}",
            f"受托人：{ag['name']}，{ag['law_firm']}律师，执业证号：{ag['license_no']}",
            '', f"现委托上述受托人在 {case_name} 一案中作为我方诉讼代理人。",
            '代理权限：特别授权，包括代为立案、承认、变更、放弃诉讼请求，进行和解，提起反诉或上诉，代收法律文书。',
            '', f"委托人：{ap['name']}", '2026年12月3日',
        ])
        files.append(('委托书', '授权委托书', p))

    p = folder / f"送达地址确认书-{c['case_no']}.pdf"
    make_pdf(p, '送达地址确认书', [
        f"案件名称：{case_name}",
        f"确认送达地址：{ap['address']}",
        f"收件人：{ap['name']}，联系电话：{ap['phone']}",
        '本人确认上述地址为有效送达地址，愿意承担相应法律后果。',
        '', f"确认人：{ap['name']}", '2026年12月3日',
    ])
    files.append(('送达地址确认书', '送达地址确认书', p))

    cur.execute('DELETE FROM agents WHERE case_id IN (SELECT id FROM cases WHERE case_no=%s)', (c['case_no'],))
    cur.execute('DELETE FROM case_files WHERE case_id IN (SELECT id FROM cases WHERE case_no=%s)', (c['case_no'],))
    cur.execute('DELETE FROM cases WHERE case_no=%s', (c['case_no'],))
    cur.execute('''INSERT INTO cases (case_no, case_name, case_type, court_name, court_province,
        case_reason, claim, facts, claim_amount, delivery_address, contact_name, contact_phone,
        applicant_name, applicant_id, applicant_phone, applicant_address, applicant_type,
        applicant_uscc, applicant_cert_type, applicant_cert_no, applicant_legal_person,
        applicant_legal_title, applicant_reg_address, applicant_gender,
        respondent_name, respondent_id, respondent_phone, respondent_address, respondent_type,
        respondent_uscc, respondent_cert_type, respondent_cert_no, respondent_legal_person,
        respondent_legal_title, respondent_reg_address, respondent_gender,
        submitter_type, has_agent, status, created_by)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,0,'mock_gen')''',
        (c['case_no'], case_name, c['case_type'], c['court_name'], c['court_province'],
         c['case_reason'], c['claim'], c['facts'], c['claim_amount'],
         ap['address'], ap['name'], ap['phone'],
         ap['name'], ap.get('id', ''), ap['phone'], ap['address'], ap['type'],
         ap.get('uscc', ''), '身份证' if ap['type'] == '自然人' else '统一社会信用代码证',
         ap.get('id') or ap.get('uscc', ''), ap.get('legal_person', ''),
         ap.get('legal_title', ''), ap.get('reg_address', ''), ap.get('gender', ''),
         rp['name'], rp.get('id', ''), rp['phone'], rp['address'], rp['type'],
         rp.get('uscc', ''), '身份证' if rp['type'] == '自然人' else '统一社会信用代码证',
         rp.get('id') or rp.get('uscc', ''), rp.get('legal_person', ''),
         rp.get('legal_title', ''), rp.get('reg_address', ''), rp.get('gender', ''),
         c['submitter_type'], 1 if c['agents'] else 0))
    case_id = cur.lastrowid
    for cat, title, path in files:
        cur.execute('INSERT INTO case_files (case_id, file_category, title, file_name, file_path, upload_status) VALUES (%s,%s,%s,%s,%s,1)',
                    (case_id, cat, title, path.name, str(path)))
    for ag in c['agents']:
        cur.execute('''INSERT INTO agents (case_id, agent_type, agent_name, agent_gender,
            agent_cert_type, agent_cert_no, agent_phone, agent_license_no, agent_law_firm)
            VALUES (%s,'执业律师',%s,'男','身份证',%s,%s,%s,%s)''',
            (case_id, ag['name'], ag['id'], ag['phone'], ag['license_no'], ag['law_firm']))
    return case_id, len(files)


# ============ 4 套保全案件 ============
PRESERVE_CASES = [
    {
        'case_no': '保全TEST-202612-01', 'preserve_category': '诉前保全', 'preserve_type': '诉前保全',
        'court_name': '广州市天河区人民法院', 'preserve_amount': 350000,
        'case_reason': '买卖合同纠纷',
        'applicant': {'type': '自然人', 'name': '陈一', 'id': '440104199201013312',
                      'phone': '13811110001', 'address': '广州市天河区体育西路100号', 'gender': '男'},
        'respondent': {'type': '自然人', 'name': '刘二', 'id': '440105198812124427',
                       'phone': '13922220002', 'address': '广州市海珠区新港东路20号', 'gender': '女'},
        'guarantee_type': '交纳保证金', 'guarantee_value': 350000, 'guarantee_object': '保证金',
        'clue': {'property_type': '存款', 'owner': '刘二', 'bank_name': '招商银行广州分行',
                 'bank_account': '6225880212345678', 'amount': 350000, 'currency': '人民币',
                 'property_province': '广东省'},
    },
    {
        'case_no': '保全TEST-202612-02', 'preserve_category': '诉讼保全', 'preserve_type': '诉讼保全',
        'court_name': '北京市海淀区人民法院', 'preserve_amount': 1200000,
        'case_reason': '民间借贷纠纷',
        'applicant': {'type': '自然人', 'name': '王建国', 'id': '110108198811220110',
                      'phone': '13801010001', 'address': '北京市海淀区知春路128号', 'gender': '男'},
        'respondent': {'type': '自然人', 'name': '李秀兰', 'id': '110105199207150326',
                       'phone': '13902020001', 'address': '北京市朝阳区望京西路45号', 'gender': '女'},
        'guarantee_type': '提供保证人', 'guarantee_value': 1200000, 'guarantor_name': '赵国庆',
        'clue': {'property_type': '房产', 'owner': '李秀兰', 'property_province': '北京市',
                 'property_location': '北京市朝阳区望京西路45号院3号楼2单元501',
                 'property_cert_no': '京(2019)朝阳区不动产权第0088776号', 'property_value': 1200000},
    },
    {
        'case_no': '保全TEST-202612-03', 'preserve_category': '诉前保全', 'preserve_type': '诉前保全',
        'court_name': '上海市浦东新区人民法院', 'preserve_amount': 180000,
        'case_reason': '房屋租赁合同纠纷',
        'applicant': {'type': '自然人', 'name': '张伟民', 'id': '110106197909300533',
                      'phone': '13801020002', 'address': '上海市浦东新区张杨路500号', 'gender': '男'},
        'respondent': {'type': '法人', 'name': '上海安居物业管理有限公司', 'uscc': '91310115MA1K4Q5X8A',
                       'legal_person': '吴建华', 'legal_title': '总经理', 'cert_no': '310110197511063318',
                       'phone': '02158800003', 'address': '上海市浦东新区世纪大道1168号',
                       'reg_address': '上海市浦东新区'},
        'guarantee_type': '设定抵押', 'guarantee_value': 180000,
        'guarantee_property_name': '张伟民名下车辆', 'mortgage_property_type': '交通运输工具',
        'clue': {'property_type': '车辆', 'owner': '上海安居物业管理有限公司',
                 'vehicle_brand_model': '别克GL8', 'vehicle_plate_no': '沪AD88866',
                 'vehicle_type': '小型普通客车', 'property_province': '上海市', 'property_value': 180000},
    },
    {
        'case_no': '保全TEST-202612-04', 'preserve_category': '诉讼保全', 'preserve_type': '诉讼保全',
        'court_name': '深圳市福田区人民法院', 'preserve_amount': 500000,
        'case_reason': '服务合同纠纷',
        'applicant': {'type': '法人', 'name': '北京恒信数据服务有限公司', 'uscc': '91110105MA01XY7K3B',
                      'legal_person': '赵天宇', 'legal_title': '董事长', 'cert_no': '110105197602144416',
                      'phone': '01064800004', 'address': '北京市朝阳区望京东园四区13号',
                      'reg_address': '北京市朝阳区'},
        'respondent': {'type': '自然人', 'name': '周敏', 'id': '110103199011280214',
                       'phone': '13603030004', 'address': '深圳市福田区莲花街道景田路77号', 'gender': '女'},
        'guarantee_type': '设定质押', 'guarantee_value': 500000,
        'guarantee_property_name': '赵天宇名下股权', 'pledge_property_type': '股权',
        'clue': {'property_type': '股权', 'owner': '周敏',
                 'stock_company_name': '深圳市恒达电子科技有限公司', 'stock_ratio': 30,
                 'stock_reg_location': '广东省', 'property_value': 500000},
    },
]


def insert_preserve(cur, c: dict):
    folder = DOC_ROOT / 'preserve' / c['case_no']
    ap, rp = c['applicant'], c['respondent']
    case_name = f"{ap['name']}诉{rp['name']}{c['case_reason']}"

    files = []

    def add(cat, fname, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        files.append((cat, fname, path))

    p = folder / '保全申请书' / f'保全申请书-{c["case_no"]}.pdf'
    make_pdf(p, '财产保全申请书', [
        f"申请人：{ap['name']}" + (f"（统一社会信用代码：{ap['uscc']}）" if ap['type'] == '法人' else f"（公民身份号码：{ap['id']}）"),
        f"被申请人：{rp['name']}" + (f"（统一社会信用代码：{rp['uscc']}）" if rp['type'] == '法人' else f"（公民身份号码：{rp['id']}）"),
        f"保全类别：{c['preserve_category']}",
        f"保全金额：人民币{c['preserve_amount']}元",
        f"担保方式：{c['guarantee_type']}",
        '', '请求事项：',
        f"请求依法查封、扣押、冻结被申请人名下价值人民币{c['preserve_amount']}元的财产。",
        '', '事实与理由：',
        f"申请人与被申请人{c['case_reason']}一案，被申请人有转移、隐匿财产的可能，情况紧急，特申请财产保全。",
        '', '此致', c['court_name'], f"申请人：{ap['name']}", '2026年12月3日',
    ])
    add('保全申请书', '保全申请书', p)

    p = folder / '起诉状' / f'起诉状-{c["case_no"]}.pdf'
    make_pdf(p, '民 事 起 诉 状', [
        f"原告：{ap['name']}", f"被告：{rp['name']}",
        f"案由：{c['case_reason']}",
        '诉讼请求：判令被告承担相应民事责任（详见主案起诉状）。',
        '', '此致', c['court_name'], f"具状人：{ap['name']}", '2026年12月3日',
    ])
    add('起诉状', '起诉状', p)

    if ap['type'] == '自然人':
        p = folder / f'申请人-{ap["name"]}-{ap["type"]}' / f'{ap["name"]}身份证明.png'
        make_id_png(p, ap['name'], ap['id'])
        add(f'申请人-{ap["name"]}-{ap["type"]}', '申请人身份证明', p)
    else:
        p = folder / f'申请人-{ap["name"]}-{ap["type"]}' / f'{ap["name"]}营业执照.png'
        make_license_png(p, ap['name'], ap['uscc'])
        add(f'申请人-{ap["name"]}-{ap["type"]}', '申请人营业执照', p)

    if rp['type'] == '自然人':
        p = folder / f'被申请人-{rp["name"]}-{rp["type"]}' / f'{rp["name"]}身份证明.png'
        make_id_png(p, rp['name'], rp['id'])
        add(f'被申请人-{rp["name"]}-{rp["type"]}', '被申请人身份证明', p)
    else:
        p = folder / f'被申请人-{rp["name"]}-{rp["type"]}' / f'{rp["name"]}营业执照.png'
        make_license_png(p, rp['name'], rp['uscc'])
        add(f'被申请人-{rp["name"]}-{rp["type"]}', '被申请人营业执照', p)

    p = folder / '证据材料' / f'证据材料-{c["case_no"]}.pdf'
    make_pdf(p, '证 据 材 料', [
        f'案由：{c["case_reason"]}',
        '证据一：双方合同/借条等基础法律关系书证；',
        '证据二：被申请人财产线索证明材料；',
        '证据三：情况紧急、可能转移财产的相关证据。',
    ])
    add('证据材料', '证据材料', p)

    p = folder / c['guarantee_type'] / f'担保材料-{c["case_no"]}.pdf'
    make_pdf(p, '担保材料', [
        f"担保方式：{c['guarantee_type']}",
        f"担保价值：人民币{c['guarantee_value']}元",
        (f"保证人：{c['guarantor_name']}，自愿为申请人{c['applicant']['name']}的财产保全申请提供连带责任保证。" if c['guarantee_type'] == '提供保证人' else
         f"担保财产：{c.get('guarantee_property_name', c['guarantee_type'])}"),
        '', f"申请人：{ap['name']}", '2026年12月3日',
    ])
    add(c['guarantee_type'], '担保材料', p)

    cur.execute('DELETE FROM preserve_agents WHERE case_id IN (SELECT id FROM preserve_cases WHERE case_no=%s)', (c['case_no'],))
    cur.execute('DELETE FROM preserve_case_files WHERE case_id IN (SELECT id FROM preserve_cases WHERE case_no=%s)', (c['case_no'],))
    cur.execute('DELETE FROM preserve_property_clues WHERE case_id IN (SELECT id FROM preserve_cases WHERE case_no=%s)', (c['case_no'],))
    cur.execute('DELETE FROM preserve_cases WHERE case_no=%s', (c['case_no'],))
    _pc_cols = ['case_no', 'case_name', 'preserve_type', 'preserve_category',
        'case_reason', 'delivery_address', 'contact_name', 'contact_phone',
        'applicant_name', 'applicant_id', 'applicant_phone', 'applicant_address', 'applicant_type',
        'applicant_uscc', 'applicant_cert_type', 'applicant_cert_no', 'applicant_legal_person',
        'applicant_legal_title', 'applicant_reg_address', 'applicant_gender', 'applicant_country', 'applicant_nation',
        'respondent_name', 'respondent_id', 'respondent_phone', 'respondent_address', 'respondent_type',
        'respondent_uscc', 'respondent_cert_type', 'respondent_legal_person',
        'respondent_legal_title', 'respondent_reg_address', 'respondent_gender', 'respondent_country', 'respondent_nation',
        'preserve_amount', 'court_name', 'guarantee_type', 'guarantee_value', 'guarantor_name',
        'guarantee_property_name', 'guarantee_object', 'mortgage_property_type', 'pledge_property_type',
        'has_guarantee']
    cur.execute(f'''INSERT INTO preserve_cases ({','.join(_pc_cols)}, submitter_type, status, created_by)
        VALUES ({','.join(['%s'] * len(_pc_cols))},'律师',0,'mock_gen')''',
        (c['case_no'], case_name, c['preserve_type'], c['preserve_category'],
         c['case_reason'], ap['address'], ap['name'], ap['phone'],
         ap['name'], ap.get('id', ''), ap['phone'], ap['address'], ap['type'],
         ap.get('uscc', ''), '身份证' if ap['type'] == '自然人' else '统一社会信用代码证',
         ap.get('id') or ap.get('uscc', ''), ap.get('legal_person', ''),
         ap.get('legal_title', ''), ap.get('reg_address', ''), ap.get('gender', ''),
         '中国', '汉族',
         rp['name'], rp.get('id', ''), rp['phone'], rp['address'], rp['type'],
         rp.get('uscc', ''), '身份证' if rp['type'] == '自然人' else '统一社会信用代码证',
         rp.get('legal_person', ''),
         rp.get('legal_title', ''), rp.get('reg_address', ''), rp.get('gender', ''),
         '中国', '汉族',
         c['preserve_amount'], c['court_name'], c['guarantee_type'], c['guarantee_value'],
         c.get('guarantor_name', ''), c.get('guarantee_property_name', ''),
         c.get('guarantee_object', ''), c.get('mortgage_property_type', ''),
         c.get('pledge_property_type', ''), 1))
    case_id = cur.lastrowid

    cl = c['clue']
    cur.execute('''INSERT INTO preserve_property_clues (case_id, property_type, owner,
        bank_name, bank_account, amount, currency, property_value,
        property_province, property_location, property_cert_no,
        vehicle_brand_model, vehicle_plate_no, vehicle_type,
        stock_company_name, stock_ratio, stock_reg_location, description)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)''',
        (case_id, cl['property_type'], cl.get('owner', ''),
         cl.get('bank_name', ''), cl.get('bank_account', ''),
         cl.get('amount') or None, cl.get('currency', ''), cl.get('property_value') or None,
         cl.get('property_province', ''), cl.get('property_location', ''),
         cl.get('property_cert_no', ''), cl.get('vehicle_brand_model', ''),
         cl.get('vehicle_plate_no', ''), cl.get('vehicle_type', ''),
         cl.get('stock_company_name', ''), cl.get('stock_ratio') or None,
         cl.get('stock_reg_location', ''), cl.get('description', '')))

    cur.execute('''INSERT INTO preserve_agents (case_id, agent_type, agent_name, agent_gender,
        agent_cert_type, agent_cert_no, agent_phone, agent_license_no, agent_law_firm)
        VALUES (%s,'执业律师','周正律师','男','身份证','110101198003154325','13703030001',
        '11101202010321098','北京京师律师事务所')''', (case_id,))

    for cat, fname, path in files:
        cur.execute('INSERT INTO preserve_case_files (case_id, file_category, file_name, file_path, upload_status) VALUES (%s,%s,%s,%s,1)',
                    (case_id, cat, path.name, str(path)))
    return case_id, len(files)


def main():
    conn = pymysql.connect(**DB)
    cur = conn.cursor()
    print('=== 立案案件 ===')
    for c in FILING_CASES:
        cid, nf = insert_filing(cur, c)
        print(f"  {c['case_no']} -> id={cid}, {nf} 份材料, {c['applicant']['name']} 诉 {c['respondent']['name']} ({c['case_reason']}, {c['court_name']})")
    print('=== 保全案件 ===')
    for c in PRESERVE_CASES:
        cid, nf = insert_preserve(cur, c)
        print(f"  {c['case_no']} -> id={cid}, {nf} 份材料, {c['applicant']['name']} 诉 {c['respondent']['name']} ({c['clue']['property_type']}, {c['guarantee_type']})")
    conn.commit()
    conn.close()
    print('全部入库完成')


if __name__ == '__main__':
    main()
