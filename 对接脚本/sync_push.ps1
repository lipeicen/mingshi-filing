# ============================================================
# 合权案件管理系统 → 法院立案管理后台  备份自动推送脚本
#
# 用法：放在合权数据库服务器上，用 Windows 计划任务在每天备份
#       完成后（建议 01:00）执行一次：
#       powershell -NoProfile -ExecutionPolicy Bypass -File sync_push.ps1
#
# 只需要修改下面【配置区】的 4 项，其他不用动。
# ============================================================

# ---------------- 配置区（只需改这里） ----------------
$BaseUrl    = "http://192.168.1.100:8100"          # 立案后台服务器的 IP 和端口
$AdminUser  = "admin"                              # 立案后台管理员账号
$AdminPass  = "在这里填管理员密码"                    # 立案后台管理员密码
$BackupDir  = "D:\DataBei\HeQuan"                  # 本机备份文件所在目录（HeQuan 主库备份）
# -----------------------------------------------------

$ErrorActionPreference = "Stop"
$LogFile = Join-Path $PSScriptRoot "sync_push.log"

function Log($msg) {
    $line = "{0}  {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $msg
    Add-Content -Path $LogFile -Value $line -Encoding UTF8
    Write-Host $line
}

try {
    # 1. 找目录里最新的 HeQuan 主库备份（自动跳过 HeQuan_CS 大库）
    $bak = Get-ChildItem -Path $BackupDir -Filter "HeQuan*.bak" -File -Recurse |
           Where-Object { $_.Name -notlike "HeQuan_CS*" } |
           Sort-Object LastWriteTime -Descending |
           Select-Object -First 1
    if (-not $bak) { throw "在 $BackupDir 下没有找到 HeQuan 主库备份(.bak)" }
    Log "找到备份: $($bak.FullName)（{0:N2} GB）" -f ($bak.Length / 1GB)

    # 2. 登录立案后台，获取令牌
    $login = Invoke-RestMethod -Uri "$BaseUrl/api/auth/login" -Method Post `
        -ContentType "application/json; charset=utf-8" `
        -Body ([System.Text.Encoding]::UTF8.GetBytes((@{username=$AdminUser; password=$AdminPass} | ConvertTo-Json)))
    $token = $login.token
    if (-not $token) { throw "登录立案后台失败，请检查账号密码" }
    Log "登录立案后台成功"

    # 3. 流式上传备份文件（支持数 GB 大文件，不占内存）
    Add-Type -AssemblyName System.Net.Http
    $client = New-Object System.Net.Http.HttpClient
    $client.Timeout = [TimeSpan]::FromHours(6)   # 大文件留足时间
    $client.DefaultRequestHeaders.Authorization =
        New-Object System.Net.Http.Headers.AuthenticationHeaderValue("Bearer", $token)
    $fs = [System.IO.File]::OpenRead($bak.FullName)
    try {
        $content = New-Object System.Net.Http.MultipartFormDataContent
        $fileContent = New-Object System.Net.Http.StreamContent($fs)
        $content.Add($fileContent, "file", $bak.Name)
        Log "开始上传，请耐心等待..."
        $resp = $client.PostAsync("$BaseUrl/api/sync/upload", $content).Result
        $body = $resp.Content.ReadAsStringAsync().Result
        if ($resp.IsSuccessStatusCode) {
            Log "上传成功: $body"
            Log "立案后台已自动开始还原+增量同步，可在后台「数据同步」页查看结果"
        } else {
            throw "上传失败 HTTP $([int]$resp.StatusCode): $body"
        }
    } finally {
        $fs.Close()
        $client.Dispose()
    }
    Log "本次推送完成"
} catch {
    Log "出错: $($_.Exception.Message)"
    exit 1
}
