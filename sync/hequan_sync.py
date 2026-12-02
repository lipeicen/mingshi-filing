# -*- coding: utf-8 -*-
"""合权案件管理系统(SQL Server备份) → 法院立案管理后台(MySQL) 同步引擎

用法:
  python sync/hequan_sync.py run <bak路径>     # 还原备份 → 抽取 → 增量同步到 MySQL
  python sync/hequan_sync.py sync-only         # 跳过还原，直接从已还原的 LocalDB 同步
  python sync/hequan_sync.py analyze <bak路径> # 只还原并盘点结构，不同步

设计:
  - 还原: sqlcmd RESTORE 到本机 LocalDB（REPLACE，幂等）
  - 抽取: sqlcmd FOR JSON 输出，避免中文/分隔符问题
  - 同步: 按 case_no 幂等 upsert 进 court_filing_civil.cases；
          材料记录进 case_files（upload_status=0 表示文件本体未到位）
  - 每次运行写 sync_runs 记录
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

import pymysql

# ============ 配置 ============
SQLCMD = r'C:/Program Files/Microsoft SQL Server/Client SDK/ODBC/170/Tools/Binn/SQLCMD.EXE'
LOCALDB = r'(localdb)\MSSQLLocalDB'
WORKDIR = Path(r'E:\KimiData\kimi\tasks\2026-11-19\16-54-35-bab4497e')
SQLDB_DIR = WORKDIR / 'sqldb'
MYSQL = dict(host='localhost', port=3306, user='root', password='lijiayu123',
             database='court_filing_civil', charset='utf8mb4')
SRC_DB = 'HeQuan'          # LocalDB 中还原后的库名
CASE_SOURCE = '合权系统'

COMPANY_HINTS = ('公司', '厂', '银行', '政府', '委员会', '集团', '合作社', '中心', '院', '所', '社')


def run_sql(sql, db='master', timeout=280):
    """通过 sqlcmd 执行 SQL。结果写入 UTF-16 临时文件读回，避免控制台代码页乱码"""
    fd, outpath = tempfile.mkstemp(suffix='.txt')
    os.close(fd)
    cmd = [SQLCMD, '-S', LOCALDB, '-E', '-d', db, '-f', '65001', '-y', '0', '-b',
           '-u', '-o', outpath, '-Q', f'SET NOCOUNT ON; {sql}']
    r = subprocess.run(cmd, capture_output=True, timeout=timeout)
    try:
        with open(outpath, 'rb') as fh:
            raw = fh.read()
    finally:
        os.unlink(outpath)
    out = raw.decode('utf-16', errors='replace').strip()
    err = r.stderr.decode('utf-8', errors='replace').strip()
    sout = r.stdout.decode('utf-8', errors='replace').strip()
    if r.returncode != 0:
        raise RuntimeError(f'sqlcmd 失败: {err or sout or out[:500]}')
    return out


_CTRL_RE = re.compile(r'[\x00-\x1f]')


def query_json(sql, db=SRC_DB, timeout=280):
    out = run_sql(f'{sql} FOR JSON PATH', db=db, timeout=timeout)
    if not out:
        return []
    out = ''.join(out.splitlines())  # FOR JSON 结果可能跨行分块
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        cleaned = _CTRL_RE.sub(' ', out)
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError as e:
            pos = e.pos or 0
            print(f'  [调试] JSON 解析仍失败 @{e.lineno}:{e.colno}: '
                  f'{cleaned[max(0, pos - 80):pos + 80]!r}')
            raise


def restore_backup(bak_path):
    """还原 .bak 到 LocalDB，库名固定 SRC_DB"""
    bak = Path(bak_path).resolve()   # sqlcmd 按自身工作目录解析路径，必须绝对路径
    if not bak.exists():
        raise FileNotFoundError(bak)
    print(f'[1/3] 还原备份 {bak.name} ...')
    t0 = time.time()
    fl = run_sql(f"RESTORE FILELISTONLY FROM DISK='{bak}'", timeout=600)
    # 解析逻辑文件名：每行格式为「LogicalName PhysicalName Type ...」，按 Type 列取 D(数据)/L(日志)
    data_name = log_name = None
    for line in fl.splitlines():
        parts = line.split('|') if '|' in line else line.split()
        if len(parts) < 3 or parts[0].strip() in ('LogicalName', ''):
            continue
        name, ftype = parts[0].strip(), parts[2].strip().upper()
        if ftype == 'D' and data_name is None:
            data_name = name
        elif ftype == 'L' and log_name is None:
            log_name = name
    if not data_name:
        raise RuntimeError(f'无法从备份解析逻辑文件名: {fl[:300]!r}')
    log_name = log_name or f'{data_name}_log'
    SQLDB_DIR.mkdir(exist_ok=True)
    sql = (f"RESTORE DATABASE {SRC_DB} FROM DISK='{bak}' WITH "
           f"MOVE '{data_name}' TO '{SQLDB_DIR / (SRC_DB + '.mdf')}', "
           f"MOVE '{log_name}' TO '{SQLDB_DIR / (SRC_DB + '_log.ldf')}', "
           f"RECOVERY, REPLACE")
    run_sql(sql, timeout=3000)
    print(f'  还原完成，耗时 {time.time() - t0:.0f}s')


def analyze():
    """盘点源库结构和数据量"""
    print('[*] 源库盘点:')
    rows = query_json(
        "SELECT t.name AS tbl, SUM(p.rows) AS cnt FROM sys.tables t "
        "JOIN sys.partitions p ON t.object_id=p.object_id AND p.index_id IN (0,1) "
        "GROUP BY t.name HAVING SUM(p.rows) > 0 ORDER BY cnt DESC")
    for r in rows[:30]:
        print(f"  {r['tbl']}: {r['cnt']}")


def extract_cases():
    """抽取案件+当事人（Case_List LEFT JOIN Case_Custom）"""
    print('[2/3] 抽取案件数据 ...')
    sql = """
    SELECT l.ID, l.CaseIdTxt, l.AyMake, l.Slfy, l.Ssbd, l.CasePrice, l.BegTime, l.Stat,
           REPLACE(REPLACE(REPLACE(CAST(l.Des AS NVARCHAR(MAX)), CHAR(13), ' '), CHAR(10), ' '), CHAR(9), ' ') AS Des,
           c.CustName, c.CustNums, c.CaseUName, c.DCustName, c.DCustNums
    FROM Case_List l
    LEFT JOIN Case_Custom c ON c.CaseId = l.ID
    WHERE l.CaseIdTxt <> '' AND l.CaseIdTxt NOT LIKE '作废%'
    """
    cases = query_json(sql, timeout=600)
    print(f'  案件 {len(cases)} 条')
    return cases


def extract_files(case_ids=None):
    """抽取材料记录（仅诉讼案件相关材料）"""
    print('  抽取材料记录 ...')
    sql = """
    SELECT ID, CaseId, Title, FilePath, FileType, FileSize, AddTime
    FROM Case_FileList
    WHERE CaseId > 0 AND FilePath <> ''
    """
    files = query_json(sql, timeout=600)
    print(f'  材料记录 {len(files)} 条')
    return files


def party_type(name):
    if not name:
        return '自然人'
    return '法人' if any(h in name for h in COMPANY_HINTS) else '自然人'


def to_date(v):
    if not v:
        return None
    return str(v)[:10]


def sync_to_mysql(cases, files):
    print('[3/3] 同步到 MySQL ...')
    conn = pymysql.connect(**MYSQL, autocommit=False)
    cur = conn.cursor(pymysql.cursors.DictCursor)
    cur.execute('''CREATE TABLE IF NOT EXISTS sync_runs (
        id INT AUTO_INCREMENT PRIMARY KEY,
        source VARCHAR(50), started_at DATETIME, finished_at DATETIME NULL,
        cases_new INT DEFAULT 0, cases_updated INT DEFAULT 0,
        files_new INT DEFAULT 0, status VARCHAR(20), message TEXT)''')
    cur.execute("INSERT INTO sync_runs (source, started_at, status) VALUES (%s, %s, 'running')",
                (CASE_SOURCE, datetime.now()))
    run_id = cur.lastrowid
    new, updated, files_new = 0, 0, 0
    try:
        # 现有案件索引
        cur.execute('SELECT id, case_no FROM cases')
        id_of_no = {r['case_no']: r['id'] for r in cur.fetchall()}
        src_id_of_no = {}   # case_no -> 源 CaseId（用于材料关联）
        for c in cases:
            case_no = str(c.get('CaseIdTxt') or '').strip()
            if not case_no:
                continue
            src_id_of_no[case_no] = c['ID']
            cust = (c.get('CustName') or '').strip()
            dcust = (c.get('DCustName') or '').strip()
            ay = (c.get('AyMake') or '').strip()
            case_name = f'{cust}诉{dcust}{ay}' if cust and dcust else (ay or case_no)
            row = {
                'case_no': case_no[:50], 'case_name': case_name[:100],
                'case_reason': ay[:200], 'court_name': (c.get('Slfy') or '')[:100],
                'applicant_name': cust[:50], 'applicant_type': party_type(cust),
                'applicant_cert_no': (c.get('CustNums') or '')[:50],
                'respondent_name': dcust[:50], 'respondent_type': party_type(dcust),
                'respondent_cert_no': (c.get('DCustNums') or '')[:50],
                'claim_amount': c.get('Ssbd') if isinstance(c.get('Ssbd'), (int, float)) else None,
                'facts': (c.get('Des') or '')[:4000],
                'apply_date': to_date(c.get('BegTime')),
                'case_source': CASE_SOURCE, 'created_by': 'hequan_sync', 'status': 0,
            }
            if case_no in id_of_no:
                cid = id_of_no[case_no]
                sets = ','.join(f'{k}=%s' for k in row if k not in ('case_no', 'created_by', 'status'))
                cur.execute(f'UPDATE cases SET {sets} WHERE id=%s',
                            [v for k, v in row.items() if k not in ('case_no', 'created_by', 'status')] + [cid])
                updated += 1
            else:
                cols = ','.join(row.keys())
                cur.execute(f'INSERT INTO cases ({cols}) VALUES ({",".join(["%s"] * len(row))})',
                            list(row.values()))
                id_of_no[case_no] = cur.lastrowid
                new += 1

        # 材料记录：按 (case_id, file_name) 幂等
        no_of_srcid = {sid: n for n, sid in src_id_of_no.items()}
        cur.execute('SELECT id, case_id, file_name FROM case_files')
        existing_files = {(r['case_id'], r['file_name']) for r in cur.fetchall()}
        for f in files:
            case_no = no_of_srcid.get(f['CaseId'])
            if not case_no or case_no not in id_of_no:
                continue
            cid = id_of_no[case_no]
            fname = os.path.basename(str(f.get('FilePath') or '').replace('/', os.sep))
            if not fname or (cid, fname) in existing_files:
                continue
            cur.execute('INSERT INTO case_files (case_id, file_category, file_name, file_path, upload_status) '
                        'VALUES (%s,%s,%s,%s,0)',
                        (cid, (f.get('Title') or '其他')[:30], fname[:100],
                         f"hequan:{f.get('FilePath')}"[:255]))
            existing_files.add((cid, fname))
            files_new += 1

        cur.execute("UPDATE sync_runs SET finished_at=%s, cases_new=%s, cases_updated=%s, files_new=%s, status='ok' WHERE id=%s",
                    (datetime.now(), new, updated, files_new, run_id))
        conn.commit()
        print(f'  同步完成: 新增案件 {new}，更新案件 {updated}，新增材料记录 {files_new}')
    except Exception as e:
        conn.rollback()
        cur.execute("UPDATE sync_runs SET finished_at=%s, status='fail', message=%s WHERE id=%s",
                    (datetime.now(), str(e)[:2000], run_id))
        conn.commit()
        raise
    finally:
        conn.close()


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    cmd = sys.argv[1]
    if cmd == 'run':
        restore_backup(sys.argv[2])
        analyze()
        sync_to_mysql(extract_cases(), extract_files())
    elif cmd == 'sync-only':
        sync_to_mysql(extract_cases(), extract_files())
    elif cmd == 'analyze':
        restore_backup(sys.argv[2])
        analyze()
    else:
        print(__doc__)


if __name__ == '__main__':
    main()
