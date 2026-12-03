import { useEffect, useState } from 'react';
import { toast } from 'sonner';
import { CloudDownload, CheckCircle2, XCircle, Loader2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { api, type PlatformFilingItem, type PlatformPreserveItem } from '@/lib/api';

type PlatformLast = Awaited<ReturnType<typeof api.platformStatus>>['last'];

const AJLB_LABEL: Record<string, string> = {
  sp: '审判', zx: '执行', pc: '破产', tj: '调解', bq: '保全', xf: '信访',
};

const ZT_BADGE: Record<string, 'default' | 'secondary' | 'destructive' | 'outline'> = {
  已立案: 'secondary',
  审核通过: 'secondary',
  已出函: 'secondary',
  待审核: 'default',
  待补充材料: 'default',
  待补正: 'default',
  待交费: 'default',
  待出函: 'default',
  变更待审核: 'default',
  变更后待出函: 'default',
  审核不通过: 'destructive',
  审核退回: 'destructive',
  不予立案: 'destructive',
  提交失败: 'destructive',
  已撤销: 'outline',
  已退保: 'outline',
};

export default function PlatformStatus() {
  const [running, setRunning] = useState(false);
  const [last, setLast] = useState<PlatformLast>(null);

  useEffect(() => {
    api.platformStatus()
      .then((r) => { setRunning(r.running); setLast(r.last); })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(async () => {
      try {
        const r = await api.platformStatus();
        if (!r.running) {
          setRunning(false);
          setLast(r.last);
          if (r.last?.error) {
            toast.error(`同步失败：${r.last.error}`);
          } else if (r.last) {
            toast.success(`同步完成：立案 ${r.last.platform_total ?? 0} 条、保全 ${r.last.preserve_total ?? 0} 条，匹配 ${r.last.matched ?? 0} 案`);
          }
        }
      } catch { /* 忽略轮询错误 */ }
    }, 3000);
    return () => window.clearInterval(timer);
  }, [running]);

  const startSync = async () => {
    try {
      await api.refreshPlatformStatus();
      toast.success('已开始同步，正在登录人民法院在线服务平台抓取「我的立案」…');
      setRunning(true);
    } catch (e) {
      toast.error(`启动失败：${(e as Error).message}`);
    }
  };

  const items: PlatformFilingItem[] = last?.items ?? [];
  const preserveItems: PlatformPreserveItem[] = last?.preserve_items ?? [];

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold">平台立案状态</h1>
        <Button size="sm" className="bg-[hsl(6,60%,42%)] text-white hover:bg-[hsl(6,60%,36%)]"
                onClick={startSync} disabled={running}>
          {running
            ? <Loader2 className="mr-1.5 h-4 w-4 animate-spin" />
            : <CloudDownload className="mr-1.5 h-4 w-4" />}
          {running ? '同步中（约30秒）…' : '立即同步'}
        </Button>
      </div>

      <Card>
        <CardHeader className="pb-2"><CardTitle className="text-base">同步概况</CardTitle></CardHeader>
        <CardContent className="text-sm">
          {!last && !running && (
            <p className="text-muted-foreground">
              还没有同步记录。点击右上角「立即同步」，系统会用绑定的法院账号登录
              zxfw.court.gov.cn，抓取「我的立案」（含审判/执行/破产/调解和独立的保全子系统）列表并回写案件状态。
              后台每天 08:17 也会自动同步一次。
            </p>
          )}
          {running && (
            <p className="flex items-center gap-2 text-muted-foreground">
              <Loader2 className="h-4 w-4 animate-spin" />
              正在登录平台抓取数据，请稍候（如遇验证码会弹出浏览器窗口，按提示操作即可）…
            </p>
          )}
          {last && !running && (
            <div className="flex flex-wrap items-center gap-x-6 gap-y-1">
              <span className="flex items-center gap-1">
                {last.error
                  ? <><XCircle className="h-4 w-4 text-[hsl(6,60%,42%)]" /> 失败：{last.error}</>
                  : <><CheckCircle2 className="h-4 w-4 text-[hsl(150,60%,32%)]" /> 同步成功</>}
              </span>
              <span className="text-muted-foreground">时间：{last.finished_at?.replace('T', ' ')}</span>
              {last.court_account && <span className="text-muted-foreground">账号：{last.court_account}</span>}
              {!last.error && (
                <>
                  <span className="text-muted-foreground">立案记录：{last.platform_total ?? 0} 条</span>
                  <span className="text-muted-foreground">保全记录：{last.preserve_total ?? 0} 条</span>
                  <span className="text-muted-foreground">匹配本系统：{(last.matched ?? 0) + (last.preserve_matched ?? 0)} 案</span>
                  <span className="text-muted-foreground">状态变更：{last.status_changed ?? 0} 案</span>
                </>
              )}
            </div>
          )}
          {last?.matched_case_nos && last.matched_case_nos.length > 0 && (
            <p className="mt-2 text-xs text-muted-foreground">
              匹配案件：{[...new Set(last.matched_case_nos)].join('、')}
            </p>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-base">平台「我的立案」记录</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>案件名称</TableHead>
                <TableHead>类别</TableHead>
                <TableHead>受理法院</TableHead>
                <TableHead>案由</TableHead>
                <TableHead>参与人</TableHead>
                <TableHead>申请时间</TableHead>
                <TableHead>平台状态</TableHead>
                <TableHead>审核意见</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {items.length === 0 && (
                <TableRow><TableCell colSpan={8} className="py-10 text-center text-muted-foreground">
                  {last ? '该账号在平台「我的立案」中暂无记录' : '尚未同步'}
                </TableCell></TableRow>
              )}
              {items.map((it, i) => (
                <TableRow key={`${it.platform_id}-${i}`}>
                  <TableCell className="font-medium">{it.ajmc || '名称暂无'}</TableCell>
                  <TableCell>{AJLB_LABEL[it.ajlb] ?? it.ajlb}</TableCell>
                  <TableCell>{it.fymc}</TableCell>
                  <TableCell>{it.laay}</TableCell>
                  <TableCell>{it.dsrMc}</TableCell>
                  <TableCell className="tnum">{it.tjsj?.slice(0, 10)}</TableCell>
                  <TableCell>
                    <Badge variant={ZT_BADGE[it.zt_text] ?? 'outline'}>{it.zt_text || it.zt}</Badge>
                  </TableCell>
                  <TableCell className="max-w-48 truncate text-muted-foreground" title={it.shyj}>
                    {it.shyj || '-'}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-base">平台「我的立案 - 保全」记录</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>申请编号</TableHead>
                <TableHead>类别</TableHead>
                <TableHead>类型</TableHead>
                <TableHead>申请法院</TableHead>
                <TableHead>申请人</TableHead>
                <TableHead>被申请人</TableHead>
                <TableHead>保全金额</TableHead>
                <TableHead>保全案号</TableHead>
                <TableHead>申请日期</TableHead>
                <TableHead>平台状态</TableHead>
                <TableHead>审核意见</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {preserveItems.length === 0 && (
                <TableRow><TableCell colSpan={11} className="py-10 text-center text-muted-foreground">
                  {last ? '该账号在平台「我的立案-保全」中暂无记录' : '尚未同步'}
                </TableCell></TableRow>
              )}
              {preserveItems.map((it, i) => (
                <TableRow key={`${it.platform_id}-${i}`}>
                  <TableCell className="tnum">{it.sqbh || '-'}</TableCell>
                  <TableCell>{it.bqlb_text || '-'}</TableCell>
                  <TableCell>{it.bqlx_text || '-'}</TableCell>
                  <TableCell>{it.fymc}</TableCell>
                  <TableCell>{it.sqrxm || '-'}</TableCell>
                  <TableCell>{it.dsrxm || '-'}</TableCell>
                  <TableCell className="tnum">
                    {it.bqje != null && it.bqje !== 0
                      ? `${Number(it.bqje).toLocaleString('zh-CN')} 元`
                      : '-'}
                  </TableCell>
                  <TableCell className="tnum">{it.bqah || '-'}</TableCell>
                  <TableCell className="tnum">{it.cjsj?.slice(0, 10)}</TableCell>
                  <TableCell>
                    <Badge variant={ZT_BADGE[it.zt_text] ?? 'outline'}>{it.zt_text || it.zt}</Badge>
                  </TableCell>
                  <TableCell className="max-w-48 truncate text-muted-foreground" title={it.shyj}>
                    {it.shyj || '-'}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <p className="text-xs text-muted-foreground">
        说明：立案记录按「案件名称」与本系统案件匹配，保全记录按「法院+申请人+被申请人+金额」与本系统保全案件匹配；
        匹配成功后回写「平台立案状态」列。立案状态映射：已立案→已立案，审核不通过/不予立案/提交失败→已驳回，
        待审核/审核通过/待补充材料等→已提交；保全只回写平台状态原文，不改变保全案件的处理状态。
      </p>
    </div>
  );
}
