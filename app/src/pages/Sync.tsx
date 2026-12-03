import { useCallback, useEffect, useRef, useState } from 'react';
import { toast } from 'sonner';
import { DatabaseZap, FileUp, RefreshCw, Loader2, CheckCircle2, XCircle, HeartPulse } from 'lucide-react';
import { openCaseFile } from '@/lib/api';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Progress } from '@/components/ui/progress';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { api, type SyncRun, type SyncPushLog, type SyncStatus, type SyncMonitor, type SyncFilesResult } from '@/lib/api';

function fmtSize(bytes: number) {
  if (bytes >= 2 ** 30) return `${(bytes / 2 ** 30).toFixed(2)} GB`;
  if (bytes >= 2 ** 20) return `${(bytes / 2 ** 20).toFixed(1)} MB`;
  return `${Math.round(bytes / 1024)} KB`;
}

export default function Sync() {
  const [status, setStatus] = useState<SyncStatus | null>(null);
  const [runs, setRuns] = useState<SyncRun[]>([]);
  const [pushLogs, setPushLogs] = useState<SyncPushLog[]>([]);
  const [monitor, setMonitor] = useState<SyncMonitor | null>(null);
  const [files, setFiles] = useState<SyncFilesResult | null>(null);
  const [fileFilter, setFileFilter] = useState<number | undefined>(undefined);
  const [caseNoQ, setCaseNoQ] = useState('');
  const [pct, setPct] = useState<number | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const load = useCallback(() => {
    api.syncStatus().then(setStatus).catch(() => { /* 忽略 */ });
    api.syncRuns().then((r) => setRuns(r.items)).catch(() => { /* 忽略 */ });
    api.syncPushLogs().then((r) => setPushLogs(r.items)).catch(() => { /* 忽略 */ });
    api.syncMonitor().then(setMonitor).catch(() => { /* 忽略 */ });
    api.syncFiles(fileFilter, caseNoQ).then(setFiles).catch(() => { /* 忽略 */ });
  }, [fileFilter, caseNoQ]);

  useEffect(() => {
    load();
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
  }, [load]);

  const doUpload = async () => {
    if (!file) {
      toast.error('请先选择备份文件（.bak / .rar / .zip）');
      return;
    }
    setUploading(true);
    setPct(0);
    try {
      const r = await api.syncUpload(file, setPct);
      toast.success(`已接收 ${r.file}（${fmtSize(r.size)}），后台开始还原同步`);
      setFile(null);
      if (inputRef.current) inputRef.current.value = '';
      load();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : '上传失败');
    } finally {
      setUploading(false);
      setPct(null);
    }
  };

  const running = status?.running;

  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div>
        <h1 className="text-xl font-semibold">合权系统数据同步</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          上传合权案件管理系统的 SQL Server 备份（.bak，或含备份的 .rar/.zip），系统自动还原并按案件编号幂等增量同步到本后台。
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <HeartPulse className="h-4 w-4" /> 对接状态监测
          </CardTitle>
        </CardHeader>
        <CardContent>
          {!monitor?.configured ? (
            <p className="text-sm text-muted-foreground">
              尚未收到对方系统的推送心跳。对方服务器部署 <code>hequan_push.ps1</code> 后，每次运行（含自检和失败）都会自动上报状态到这里。
            </p>
          ) : (
            <div className="space-y-3">
              <div className="flex items-center gap-3">
                <span className={`inline-block h-3 w-3 rounded-full ${
                  monitor.health === 'ok' ? 'bg-[hsl(140,60%,45%)]' :
                  monitor.health === 'unknown' ? 'bg-gray-400' : 'bg-[hsl(0,70%,55%)]'}`} />
                <span className="text-sm font-medium">
                  {monitor.health === 'ok' && '对接正常'}
                  {monitor.health === 'error' && '对方脚本最近一次运行失败'}
                  {monitor.health === 'timeout' && `超过 ${monitor.timeout_min} 分钟未收到心跳，对方脚本可能已停止`}
                </span>
                <span className="text-xs text-muted-foreground">
                  24 小时内运行 {monitor.total_24h} 次，失败 {monitor.fails_24h} 次
                </span>
              </div>
              {monitor.last && (
                <div className="grid grid-cols-2 gap-x-6 gap-y-1.5 text-sm md:grid-cols-4">
                  <div><span className="text-muted-foreground">最近心跳：</span>{monitor.last.created_at}（{monitor.minutes_since} 分钟前）</div>
                  <div><span className="text-muted-foreground">对方服务器：</span>{monitor.last.host || '—'}</div>
                  <div><span className="text-muted-foreground">数据库：</span>{monitor.last.db_server} / {monitor.last.db_name}</div>
                  <div><span className="text-muted-foreground">模式：</span>{monitor.last.mode === 'test' ? '自检' : '正式推送'}</div>
                </div>
              )}
              {monitor.last && (
                <p className="text-sm text-muted-foreground">{monitor.last.message}</p>
              )}
              {monitor.health === 'error' && monitor.last_fail?.message && (
                <div className="rounded-md bg-[hsl(0,70%,96%)] px-3 py-2 text-sm text-[hsl(0,60%,40%)]">
                  最近错误（{monitor.last_fail.created_at}）：{monitor.last_fail.message}
                </div>
              )}
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <FileUp className="h-4 w-4" /> 上传备份文件
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="flex items-center gap-3">
            <input
              ref={inputRef}
              type="file"
              accept=".bak,.rar,.zip"
              disabled={uploading || running}
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="block w-full text-sm text-muted-foreground file:mr-3 file:rounded-md file:border-0 file:bg-primary file:px-3 file:py-2 file:text-sm file:text-primary-foreground hover:file:opacity-90 disabled:opacity-50"
            />
            <Button onClick={doUpload} disabled={!file || uploading || running} className="shrink-0">
              {uploading ? <Loader2 className="mr-1.5 h-4 w-4 animate-spin" /> : <DatabaseZap className="mr-1.5 h-4 w-4" />}
              {uploading ? '上传中' : '上传并同步'}
            </Button>
          </div>
          {pct !== null && <Progress value={pct} className="h-2" />}
          {file && !uploading && (
            <div className="text-xs text-muted-foreground">{file.name} · {fmtSize(file.size)}</div>
          )}
          {running && (
            <div className="flex items-center gap-2 rounded-md bg-[hsl(210,80%,96%)] px-3 py-2 text-sm text-[hsl(210,70%,35%)]">
              <Loader2 className="h-4 w-4 animate-spin" />
              正在同步：{status?.current_file}（开始于 {status?.started_at}），大文件还原可能需要数十分钟，请耐心等待
            </div>
          )}
          {!running && status?.last_result && (
            <div className={`flex items-center gap-2 rounded-md px-3 py-2 text-sm ${
              status.last_result === 'ok'
                ? 'bg-[hsl(140,50%,95%)] text-[hsl(140,60%,30%)]'
                : 'bg-[hsl(0,70%,96%)] text-[hsl(0,60%,40%)]'}`}>
              {status.last_result === 'ok'
                ? <><CheckCircle2 className="h-4 w-4" /> 上次同步成功（{status.current_file}，完成于 {status.finished_at}）</>
                : <><XCircle className="h-4 w-4" /> 上次同步失败（{status.current_file}），详见下方日志</>}
            </div>
          )}
          {status?.log && (
            <pre className="max-h-56 overflow-auto rounded-md bg-[hsl(220,20%,10%)] p-3 text-xs leading-relaxed text-[hsl(120,30%,75%)] whitespace-pre-wrap">
              {status.log}
            </pre>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between space-y-0">
          <CardTitle className="text-base">同步记录</CardTitle>
          <Button variant="outline" size="sm" onClick={load}>
            <RefreshCw className="mr-1.5 h-3.5 w-3.5" /> 刷新
          </Button>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-14">ID</TableHead>
                <TableHead>来源</TableHead>
                <TableHead>开始时间</TableHead>
                <TableHead>完成时间</TableHead>
                <TableHead className="text-right">新增案件</TableHead>
                <TableHead className="text-right">更新案件</TableHead>
                <TableHead className="text-right">新增材料</TableHead>
                <TableHead>状态</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {runs.length === 0 && (
                <TableRow><TableCell colSpan={8} className="py-8 text-center text-muted-foreground">暂无同步记录</TableCell></TableRow>
              )}
              {runs.map((r) => (
                <TableRow key={r.id}>
                  <TableCell>{r.id}</TableCell>
                  <TableCell>{r.source}</TableCell>
                  <TableCell className="whitespace-nowrap">{r.started_at}</TableCell>
                  <TableCell className="whitespace-nowrap">{r.finished_at ?? '—'}</TableCell>
                  <TableCell className="text-right">{r.cases_new}</TableCell>
                  <TableCell className="text-right">{r.cases_updated}</TableCell>
                  <TableCell className="text-right">{r.files_new}</TableCell>
                  <TableCell>
                    {r.status === 'ok' && <Badge className="bg-[hsl(140,60%,38%)]">成功</Badge>}
                    {r.status === 'running' && <Badge variant="secondary">进行中</Badge>}
                    {r.status === 'fail' && <Badge variant="destructive" title={r.message ?? ''}>失败</Badge>}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between space-y-0">
          <CardTitle className="text-base">接口推送记录（实时同步）</CardTitle>
          <Button variant="outline" size="sm" onClick={load}>
            <RefreshCw className="mr-1.5 h-3.5 w-3.5" /> 刷新
          </Button>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-14">ID</TableHead>
                <TableHead>来源</TableHead>
                <TableHead>接收时间</TableHead>
                <TableHead className="text-right">推送案件</TableHead>
                <TableHead className="text-right">新增</TableHead>
                <TableHead className="text-right">更新</TableHead>
                <TableHead className="text-right">材料元数据</TableHead>
                <TableHead>状态</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {pushLogs.length === 0 && (
                <TableRow><TableCell colSpan={8} className="py-8 text-center text-muted-foreground">暂无接口推送记录</TableCell></TableRow>
              )}
              {pushLogs.map((r) => (
                <TableRow key={r.id}>
                  <TableCell>{r.id}</TableCell>
                  <TableCell>{r.source}</TableCell>
                  <TableCell className="whitespace-nowrap">{r.received_at}</TableCell>
                  <TableCell className="text-right">{r.cases_in}</TableCell>
                  <TableCell className="text-right">{r.cases_inserted}</TableCell>
                  <TableCell className="text-right">{r.cases_updated}</TableCell>
                  <TableCell className="text-right">{r.materials_new}</TableCell>
                  <TableCell>
                    {r.status === 'ok' && <Badge className="bg-[hsl(140,60%,38%)]">成功</Badge>}
                    {r.status === 'running' && <Badge variant="secondary">处理中</Badge>}
                    {r.status === 'fail' && <Badge variant="destructive" title={r.message ?? ''}>失败</Badge>}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between space-y-0">
          <CardTitle className="text-base">
            同步材料文件清单
            {files && (
              <span className="ml-2 text-sm font-normal text-muted-foreground">
                共 {files.total} 个 · 已传 {files.uploaded} · 待传 {files.pending}
              </span>
            )}
          </CardTitle>
          <div className="flex items-center gap-2">
            <Input
              placeholder="按案号筛选，如 第0004号"
              value={caseNoQ}
              onChange={(e) => setCaseNoQ(e.target.value)}
              className="h-8 w-52 text-sm"
            />
            {([['全部', undefined], ['已传', 1], ['待传', 0]] as const).map(([label, v]) => (
              <Button key={label} variant={fileFilter === v ? 'default' : 'outline'} size="sm"
                      onClick={() => setFileFilter(v)}>
                {label}
              </Button>
            ))}
          </div>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>案号</TableHead>
                <TableHead>材料名称</TableHead>
                <TableHead>分类</TableHead>
                <TableHead>状态</TableHead>
                <TableHead>入库时间</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {(!files || files.items.length === 0) && (
                <TableRow><TableCell colSpan={5} className="py-8 text-center text-muted-foreground">暂无同步材料</TableCell></TableRow>
              )}
              {files?.items.map((f) => (
                <TableRow key={f.id}>
                  <TableCell className="whitespace-nowrap">{f.case_no}</TableCell>
                  <TableCell>
                    {f.upload_status === 1 ? (
                      <button
                        type="button"
                        className="text-[hsl(210,70%,40%)] underline-offset-2 hover:underline"
                        onClick={() => openCaseFile(f.id, f.title || f.file_name).catch((e) => toast.error(e instanceof Error ? e.message : '打开失败'))}
                      >
                        {f.title || f.file_name}
                      </button>
                    ) : (
                      <span className="text-muted-foreground">{f.title || f.file_name}</span>
                    )}
                  </TableCell>
                  <TableCell><Badge variant="outline">{f.file_category}</Badge></TableCell>
                  <TableCell>
                    {f.upload_status === 1
                      ? <Badge className="bg-[hsl(140,60%,38%)]">已传</Badge>
                      : <Badge variant="secondary">待传</Badge>}
                  </TableCell>
                  <TableCell className="whitespace-nowrap">{f.created_at ?? '—'}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          {files && files.items.length >= 500 && (
            <p className="mt-2 text-xs text-muted-foreground">仅显示最近 500 条，完整数据请在案件详情页查看</p>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle className="text-base">接口对接说明（对方系统实时推送）</CardTitle></CardHeader>
        <CardContent className="space-y-2 text-sm text-muted-foreground">
          <p>对方服务器运行推送脚本 <code>hequan_push.ps1</code>（见交付目录 <code>对接脚本/</code>），读取其 SQL Server 案件表，
            按接口约定完成字段映射后推送到本系统，每 10 分钟一次即为准实时。接口如下：</p>
          <pre className="overflow-auto rounded-md bg-muted p-3 text-xs leading-relaxed">
{`# 1. 登录获取令牌
POST /api/auth/login        {"username":"...","password":"..."} → token

# 2. 推送案件（批量 JSON，按 case_no 幂等 upsert，含材料元数据）
POST /api/sync/push/cases   Authorization: Bearer <token>
  {"source":"合权系统","cases":[{"case_no":"...","case_name":"...","applicant_name":"...",
    "respondent_name":"...","case_reason":"...","court_name":"...","claim_amount":0,
    "facts":"...","apply_date":"YYYY-MM-DD","materials":[{"title":"起诉状","file_name":"x.pdf",
    "file_path":"对方相对路径","file_type":"pdf","file_size":12345}]}]}

# 3. 推送材料文件本体（multipart，关联案号，重复传覆盖）
POST /api/sync/push/files   Authorization: Bearer <token>
  form-data: file=<文件>  case_no=...  title=...  source_path=...`}
          </pre>
          <p>同一案件编号重复推送只会更新，不会产生重复案件；材料文件保存到 <code>documents/uploads/synced/&lt;案号&gt;/</code> 并自动关联案件。</p>
        </CardContent>
      </Card>
    </div>
  );
}
