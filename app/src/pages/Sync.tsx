import { useCallback, useEffect, useRef, useState } from 'react';
import { toast } from 'sonner';
import { DatabaseZap, FileUp, RefreshCw, Loader2, CheckCircle2, XCircle } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Progress } from '@/components/ui/progress';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { api, type SyncRun, type SyncStatus } from '@/lib/api';

function fmtSize(bytes: number) {
  if (bytes >= 2 ** 30) return `${(bytes / 2 ** 30).toFixed(2)} GB`;
  if (bytes >= 2 ** 20) return `${(bytes / 2 ** 20).toFixed(1)} MB`;
  return `${Math.round(bytes / 1024)} KB`;
}

export default function Sync() {
  const [status, setStatus] = useState<SyncStatus | null>(null);
  const [runs, setRuns] = useState<SyncRun[]>([]);
  const [pct, setPct] = useState<number | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const load = useCallback(() => {
    api.syncStatus().then(setStatus).catch(() => { /* 忽略 */ });
    api.syncRuns().then((r) => setRuns(r.items)).catch(() => { /* 忽略 */ });
  }, []);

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
        <CardHeader><CardTitle className="text-base">接口对接说明（对方服务器自动推送）</CardTitle></CardHeader>
        <CardContent className="space-y-2 text-sm text-muted-foreground">
          <p>对方可按以下方式定时把备份推送到本系统（以 curl 为例，任何语言均可实现）：</p>
          <pre className="overflow-auto rounded-md bg-muted p-3 text-xs leading-relaxed">
{`# 1. 登录获取令牌（管理员账号）
TOKEN=$(curl -s -X POST http://<本机IP>:8100/api/auth/login \\
  -H "Content-Type: application/json" \\
  -d '{"username":"<管理员账号>","password":"<密码>"}' | python -c "import sys,json;print(json.load(sys.stdin)['token'])")

# 2. 上传当天备份（文件较大时请确保网络稳定，接口不限大小）
curl -X POST http://<本机IP>:8100/api/sync/upload \\
  -H "Authorization: Bearer $TOKEN" \\
  -F "file=@D:\\backup\\HeQuan_backup_xxx.bak"`}
          </pre>
          <p>上传成功后服务端自动完成解压、还原与增量同步；同一案件编号重复同步只会更新，不会产生重复案件。</p>
        </CardContent>
      </Card>
    </div>
  );
}
