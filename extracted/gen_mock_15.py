# -*- coding: utf-8 -*-
"""生成 15 套模拟立案案件（用于测试平台「我的立案」翻页同步）。
复用 gen_mock_test_sets 的材料生成与入库逻辑。幂等：同案号先删后插。
"""
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

import pymysql
from gen_mock_test_sets import insert_filing, DB

# 已通过平台校验的证件号池（循环使用）
IDS = ['110108198811220110', '110105199207150326', '110106197909300533',
       '110102198504180747', '110114199603250958', '110105198206120163',
       '110103199011280214', '440104199201013312', '440105198812124427',
       '310110197511063318', '110105197602144416']

COURTS = [
    ('北京', '北京市海淀区人民法院'), ('广东', '广州市天河区人民法院'),
    ('上海', '上海市浦东新区人民法院'), ('广东', '深圳市福田区人民法院'),
    ('天津', '天津市和平区人民法院'), ('浙江', '杭州市西湖区人民法院'),
    ('四川', '成都市锦江区人民法院'), ('湖北', '武汉市江汉区人民法院'),
    ('江苏', '南京市鼓楼区人民法院'), ('重庆', '重庆市渝中区人民法院'),
    ('陕西', '西安市雁塔区人民法院'), ('江苏', '苏州市姑苏区人民法院'),
    ('湖南', '长沙市芙蓉区人民法院'), ('河南', '郑州市金水区人民法院'),
    ('山东', '青岛市市南区人民法院'),
]

REASONS = ['民间借贷纠纷', '买卖合同纠纷', '房屋租赁合同纠纷', '服务合同纠纷', '劳务合同纠纷',
           '借款合同纠纷', '租赁合同纠纷', '承揽合同纠纷', '运输合同纠纷', '建设工程施工合同纠纷',
           '物业服务合同纠纷', '保险纠纷', '侵权责任纠纷', '不当得利纠纷', '合伙合同纠纷']

AMOUNTS = [50000, 120000, 86000, 230000, 45000, 310000, 78000, 156000, 92000, 480000,
           36000, 210000, 67000, 134000, 99000]


def build_case(i: int) -> dict:
    no = f'TEST-2026-P{i:02d}'
    prov, court = COURTS[i - 1]
    reason = REASONS[i - 1]
    amount = AMOUNTS[i - 1]
    aname = f'测试原告{i:02d}'
    rname = f'测试被告{i:02d}'
    aid = IDS[(i - 1) % len(IDS)]
    rid = IDS[i % len(IDS)]
    return {
        'case_no': no, 'case_type': '民事案件', 'court_province': prov,
        'court_name': court, 'case_reason': reason,
        'claim_amount': amount, 'submitter_type': '律师',
        'claim': f'判令被告向原告支付款项人民币{amount}元及相应利息（测试案件{i:02d}，请勿受理）。',
        'facts': f'本案为系统联调测试案件（编号{i:02d}）。原告主张被告因{reason}欠付{amount}元，经多次催告未果，特提起诉讼。诉讼请求与事实理由均为测试数据。',
        'applicant': {'type': '自然人', 'name': aname, 'id': aid,
                      'phone': f'138000{i:05d}'[:11], 'address': f'{court[:2]}市测试路{i}号', 'gender': '男'},
        'respondent': {'type': '自然人', 'name': rname, 'id': rid,
                       'phone': f'139000{i:05d}'[:11], 'address': f'{court[:2]}市被测路{i}号', 'gender': '女'},
        'agents': [{'name': '周正律师', 'id': '110101198003154325', 'phone': '13703030001',
                    'license_no': '11101202010321098', 'law_firm': '北京京师律师事务所'}],
    }


def main():
    conn = pymysql.connect(**DB)
    cur = conn.cursor()
    ids = []
    for i in range(1, 16):
        c = build_case(i)
        cid, nf = insert_filing(cur, c)
        ids.append(cid)
        print(f"  {c['case_no']} -> id={cid}, {nf} 份材料, {c['court_name']} ({c['case_reason']})")
    conn.commit()
    conn.close()
    print('15 案入库完成，ids:', ','.join(map(str, ids)))


if __name__ == '__main__':
    main()
