import { useEffect, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Input } from '@/components/ui/input';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from '@/components/ui/dialog';
import { api, type AdminUser } from '@/lib/api';
import { toast } from 'sonner';
import { UserPlus, KeyRound, Power } from 'lucide-react';

export default function Admins() {
  const [items, setItems] = useState<AdminUser[]>([]);
  const [showCreate, setShowCreate] = useState(false);
  const [resetTarget, setResetTarget] = useState<AdminUser | null>(null);
  const [form, setForm] = useState({ username: '', password: '', display_name: '' });
  const [newPwd, setNewPwd] = useState('');

  const load = () => api.adminUsers().then((r) => setItems(r.items)).catch((e) => toast.error(String(e)));
  useEffect(() => { load(); }, []);

  const create = async () => {
    try {
      await api.adminCreate(form.username.trim(), form.password, form.display_name.trim());
      toast.success(`账号 ${form.username} 已创建`);
      setShowCreate(false);
      setForm({ username: '', password: '', display_name: '' });
      load();
    } catch (e) { toast.error(String(e)); }
  };

  const toggle = async (u: AdminUser) => {
    try {
      await api.adminToggle(u.id);
      toast.success(u.is_active ? `已停用 ${u.username}` : `已启用 ${u.username}`);
      load();
    } catch (e) { toast.error(String(e)); }
  };

  const resetPwd = async () => {
    if (!resetTarget) return;
    try {
      await api.adminResetPassword(resetTarget.id, newPwd);
      toast.success(`已重置 ${resetTarget.username} 的密码`);
      setResetTarget(null);
      setNewPwd('');
    } catch (e) { toast.error(String(e)); }
  };

  return (
    <div className="space-y-4 p-6">
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle className="text-base">管理员账号</CardTitle>
          <Button size="sm" onClick={() => setShowCreate(true)}>
            <UserPlus className="mr-1 h-4 w-4" />新建账号
          </Button>
        </CardHeader>
        <CardContent className="p-0">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>用户名</TableHead>
                <TableHead>姓名</TableHead>
                <TableHead>角色</TableHead>
                <TableHead>绑定法院账号</TableHead>
                <TableHead>状态</TableHead>
                <TableHead>创建时间</TableHead>
                <TableHead className="text-right">操作</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {items.map((u) => (
                <TableRow key={u.id}>
                  <TableCell className="font-medium">{u.username}</TableCell>
                  <TableCell>{u.display_name || '—'}</TableCell>
                  <TableCell>
                    {u.is_super
                      ? <Badge>超级管理员</Badge>
                      : <Badge variant="secondary">普通管理员</Badge>}
                  </TableCell>
                  <TableCell>{u.bound_court_account ?? '未绑定'}</TableCell>
                  <TableCell>
                    {u.is_active
                      ? <Badge variant="outline" className="text-[hsl(150,60%,38%)]">启用</Badge>
                      : <Badge variant="destructive">已停用</Badge>}
                  </TableCell>
                  <TableCell className="text-muted-foreground">{u.created_at}</TableCell>
                  <TableCell className="text-right">
                    {!u.is_super && (
                      <div className="flex justify-end gap-2">
                        <Button size="sm" variant="outline" onClick={() => { setResetTarget(u); setNewPwd(''); }}>
                          <KeyRound className="mr-1 h-3.5 w-3.5" />重置密码
                        </Button>
                        <Button size="sm" variant={u.is_active ? 'destructive' : 'default'} onClick={() => toggle(u)}>
                          <Power className="mr-1 h-3.5 w-3.5" />{u.is_active ? '停用' : '启用'}
                        </Button>
                      </div>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <p className="text-sm text-muted-foreground">
        说明：普通管理员只能看到自己创建的案件、保全、材料和运行记录；超级管理员（admin）可见全部。
        每个账号在「账号管理」页绑定自己的法院平台账号后，立案/保全即以本人身份提交。停用账号立即生效（其登录态随之失效）。
      </p>

      <Dialog open={showCreate} onOpenChange={setShowCreate}>
        <DialogContent>
          <DialogHeader><DialogTitle>新建管理员账号</DialogTitle></DialogHeader>
          <div className="space-y-3">
            <Input placeholder="登录用户名（必填）" value={form.username}
                   onChange={(e) => setForm({ ...form, username: e.target.value })} />
            <Input placeholder="姓名（选填，如 张三）" value={form.display_name}
                   onChange={(e) => setForm({ ...form, display_name: e.target.value })} />
            <Input placeholder="初始密码（至少 6 位）" type="password" value={form.password}
                   onChange={(e) => setForm({ ...form, password: e.target.value })} />
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setShowCreate(false)}>取消</Button>
            <Button onClick={create} disabled={!form.username.trim() || form.password.length < 6}>创建</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={!!resetTarget} onOpenChange={() => setResetTarget(null)}>
        <DialogContent>
          <DialogHeader><DialogTitle>重置密码：{resetTarget?.username}</DialogTitle></DialogHeader>
          <Input placeholder="新密码（至少 6 位）" type="password" value={newPwd}
                 onChange={(e) => setNewPwd(e.target.value)} />
          <DialogFooter>
            <Button variant="outline" onClick={() => setResetTarget(null)}>取消</Button>
            <Button onClick={resetPwd} disabled={newPwd.length < 6}>确认重置</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
