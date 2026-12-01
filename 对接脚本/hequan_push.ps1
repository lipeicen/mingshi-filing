# ============================================================
# 合权案件管理系统 → 法院立案管理后台  数据实时推送脚本
#
# 原理：直接读本机 SQL Server 的案件表 → 按接口约定做字段映射
#       → 推送新增/变更的案件数据和材料文件到立案后台。
#       按 AddTime 水位增量推送，幂等（重复推不会产生重复案件）。
#
# 用法：powershell -NoProfile -ExecutionPolicy Bypass -File hequan_push.ps1
#       建议用 Windows 计划任务每 10 分钟跑一次（对接说明.md 有建任务命令）。
#       首次配置时先用 -Test 自检（只验证连接并预览，不推送任何数据）：
#       powershell -NoProfile -ExecutionPolicy Bypass -File hequan_push.ps1 -Test
#
# 只需修改下面【配置区】，其他不用动。
# ============================================================
param([switch]$Test)

# ---------------- 配置区（只需改这里） ----------------
# 合权数据库连接（SqlUser/SqlPass 留空则用 Windows 集成认证）
$SqlServer  = "localhost"                 # SQL Server 地址，如 localhost 或 192.168.x.x\实例名
$SqlDb      = "LawService"                # 合权系统数据库名
$SqlUser    = ""                          # SQL 登录名（留空 = 用 Windows 集成认证）
$SqlPass    = ""                          # SQL 密码

# 立案后台接口
$BaseUrl    = "http://192.168.1.100:8100" # 立案后台服务器 IP 和端口
$AdminUser  = "admin"                     # 立案后台管理员账号
$AdminPass  = "在这里填管理员密码"          # 立案后台管理员密码

# 材料文件（FilePath 是相对于此根目录的路径，如 1231/Archives/2026/xx.pdf）
$FileRoot   = "D:\LawService"             # 合权材料文件根目录
$UploadFiles = $true                      # 是否上传材料文件本体（false 则只传案件数据）

# 增量参数（一般不用改）
$BatchSize   = 100                        # 每批推送案件数
$OverlapDays = 1                          # 水位回看天数（覆盖时钟误差和近期变更）
# -----------------------------------------------------

$ErrorActionPreference = "Stop"
$StateFile = Join-Path $PSScriptRoot "hequan_push_state.json"
$LogFile   = Join-Path $PSScriptRoot "hequan_push.log"

function Log($msg) {
    $line = "{0}  {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $msg
    Add-Content -Path $LogFile -Value $line -Encoding UTF8
    Write-Host $line
}

function Get-SqlConnection {
    if ($SqlUser) {
        $cs = "Server=$SqlServer;Database=$SqlDb;User ID=$SqlUser;Password=$SqlPass;TrustServerCertificate=True"
    } else {
        $cs = "Server=$SqlServer;Database=$SqlDb;Integrated Security=True"
    }
    $conn = New-Object System.Data.SqlClient.SqlConnection($cs)
    $conn.Open()
    return $conn
}

function Invoke-Sql($conn, $sql) {
    $cmd = $conn.CreateCommand()
    $cmd.CommandText = $sql
    $cmd.CommandTimeout = 300
    $da = New-Object System.Data.SqlClient.SqlDataAdapter($cmd)
    $dt = New-Object System.Data.DataTable
    [void]$da.Fill($dt)
    return ,$dt   # 逗号阻止 PowerShell 把 DataTable 展开成行数组
}

function Get-Token {
    $body = [System.Text.Encoding]::UTF8.GetBytes((@{username=$AdminUser; password=$AdminPass} | ConvertTo-Json))
    $login = Invoke-RestMethod -Uri "$BaseUrl/api/auth/login" -Method Post `
        -ContentType "application/json; charset=utf-8" -Body $body
    if (-not $login.token) { throw "登录立案后台失败，请检查账号密码" }
    return $login.token
}

function Get-HttpClient($token) {
    Add-Type -AssemblyName System.Net.Http
    $client = New-Object System.Net.Http.HttpClient
    $client.Timeout = [TimeSpan]::FromHours(2)
    $client.DefaultRequestHeaders.Authorization =
        New-Object System.Net.Http.Headers.AuthenticationHeaderValue("Bearer", $token)
    return $client
}

function Post-Json($client, $url, $obj) {
    $json = ConvertTo-Json -InputObject $obj -Depth 8 -Compress
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($json)
    $content = New-Object System.Net.Http.ByteArrayContent(,$bytes)
    $content.Headers.ContentType = New-Object System.Net.Http.Headers.MediaTypeHeaderValue("application/json")
    $content.Headers.ContentType.CharSet = "utf-8"
    $resp = $client.PostAsync($url, $content).Result
    $body = $resp.Content.ReadAsStringAsync().Result
    if (-not $resp.IsSuccessStatusCode) { throw "POST $url 失败 HTTP $([int]$resp.StatusCode): $body" }
    return ($body | ConvertFrom-Json)
}

function Send-MaterialFile($client, $caseNo, $title, $filePath) {
    $full = Join-Path $FileRoot $filePath
    if (-not (Test-Path $full -PathType Leaf)) { return $false }
    $fs = [System.IO.File]::OpenRead($full)
    try {
        $content = New-Object System.Net.Http.MultipartFormDataContent
        $fc = New-Object System.Net.Http.StreamContent($fs)
        $content.Add($fc, "file", [System.IO.Path]::GetFileName($full))
        $content.Add((New-Object System.Net.Http.StringContent($caseNo)), "case_no")
        $content.Add((New-Object System.Net.Http.StringContent("$title")), "title")
        $content.Add((New-Object System.Net.Http.StringContent("$filePath")), "source_path")
        $resp = $client.PostAsync("$BaseUrl/api/sync/push/files", $content).Result
        return $resp.IsSuccessStatusCode
    } catch {
        Log "  材料上传失败 $filePath : $($_.Exception.Message)"
        return $false
    } finally {
        $fs.Close()
    }
}

function To-Num($v) {
    $d = 0.0
    if ([double]::TryParse("$v", [ref]$d)) { return $d }
    return $null
}

function To-DateStr($v) {
    if ($v -is [datetime]) { return $v.ToString("yyyy-MM-dd") }
    return ""
}

# ============ 主流程 ============
try {
    # 1. 读取水位（首次运行从很早时间开始 = 全量同步）
    $watermark = [datetime]"2000-01-01"
    if (Test-Path $StateFile) {
        $state = Get-Content $StateFile -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($state.last_case_time) { $watermark = [datetime]$state.last_case_time }
    }
    $queryAfter = $watermark.AddDays(-$OverlapDays)
    Log "开始推送，增量水位: $($queryAfter.ToString('yyyy-MM-dd HH:mm:ss'))"

    $conn = Get-SqlConnection
    Log "数据库连接正常（$SqlServer / $SqlDb）"

    # 2. 抽取增量案件（字段映射在此 SQL 与下方对象构造中完成）
    $sql = @"
SELECT l.ID, l.CaseIdTxt, l.AyMake, l.Slfy, l.Ssbd, l.BegTime, l.AddTime,
       REPLACE(REPLACE(REPLACE(CAST(l.Des AS NVARCHAR(MAX)), CHAR(13), ' '), CHAR(10), ' '), CHAR(9), ' ') AS Des,
       c.CustName, c.CustNums, c.DCustName, c.DCustNums
FROM Case_List l
LEFT JOIN Case_Custom c ON c.CaseId = l.ID
WHERE l.CaseIdTxt <> '' AND l.CaseIdTxt NOT LIKE '作废%'
  AND l.AddTime > '$($queryAfter.ToString("yyyy-MM-dd HH:mm:ss"))'
ORDER BY l.AddTime
"@
    $cases = Invoke-Sql $conn $sql
    Log "增量案件: $($cases.Rows.Count) 件"

    # ===== 自检模式：只验证连接并预览，不推送、不写水位 =====
    if ($Test) {
        Log "【自检模式】不会推送任何数据"
        $show = $cases.Rows | Select-Object -First 5
        foreach ($r in $show) {
            Log "  案件示例: $($r.CaseIdTxt) | $($r.CustName) 诉 $($r.DCustName) | $($r.AyMake)"
        }
        if ($cases.Rows.Count -gt 5) { Log "  ... 其余 $($cases.Rows.Count - 5) 件略" }
        # 材料文件可得性检查
        if ($cases.Rows.Count -gt 0 -and $UploadFiles) {
            $ids = ($cases.Rows | ForEach-Object { [int]$_.ID }) -join ','
            $fr = Invoke-Sql $conn (
                "SELECT FilePath FROM Case_FileList WHERE CaseId IN ($ids) AND FilePath <> ''")
            $exist = 0
            foreach ($f in $fr.Rows) {
                if (Test-Path (Join-Path $FileRoot "$($f.FilePath)") -PathType Leaf) { $exist++ }
            }
            Log "材料文件检查: 记录 $($fr.Rows.Count) 条，磁盘存在 $exist 个（根目录 $FileRoot）"
            if ($fr.Rows.Count -gt 0 -and $exist -eq 0) {
                Log "  ⚠ 一条都找不到，请检查 `$FileRoot 配置是否指向材料根目录"
            }
        }
        # 立案后台连通性
        try {
            [void](Get-Token)
            Log "立案后台登录正常（$BaseUrl）"
        } catch {
            Log "立案后台连接失败: $($_.Exception.Message)"
            Log "  请检查 `$BaseUrl、账号密码，以及到 ${BaseUrl} 的网络是否可达"
        }
        $conn.Close()
        Log "自检完成。确认无误后去掉 -Test 正式运行"
        exit 0
    }

    $token = Get-Token
    Log "立案后台登录正常"
    $client = Get-HttpClient $token

    $maxTime = $watermark
    $totalIn = $totalUpd = $totalFiles = 0

    # 3. 分批推送
    for ($i = 0; $i -lt $cases.Rows.Count; $i += $BatchSize) {
        $batchRows = $cases.Rows | Select-Object -Skip $i -First $BatchSize
        $ids = ($batchRows | ForEach-Object { [int]$_.ID }) -join ','
        # 本批案件的材料元数据
        $fileRows = Invoke-Sql $conn (
            "SELECT CaseId, Title, FilePath, FileType, FileSize FROM Case_FileList " +
            "WHERE CaseId IN ($ids) AND FilePath <> ''")
        $matByCase = @{}
        foreach ($fr in $fileRows.Rows) {
            $cid = [int]$fr.CaseId
            if (-not $matByCase.ContainsKey($cid)) { $matByCase[$cid] = @() }
            $fname = [System.IO.Path]::GetFileName("$($fr.FilePath)".Replace('/', '\'))
            $matByCase[$cid] += ,@{
                title = "$($fr.Title)"; file_name = $fname; file_path = "$($fr.FilePath)"
                file_type = "$($fr.FileType)"; file_size = [int64]$fr.FileSize
            }
        }
        $list = @()
        foreach ($r in $batchRows) {
            $cust = "$($r.CustName)".Trim(); $dcust = "$($r.DCustName)".Trim(); $ay = "$($r.AyMake)".Trim()
            $name = if ($cust -and $dcust) { "${cust}诉${dcust}${ay}" } elseif ($ay) { $ay } else { "$($r.CaseIdTxt)".Trim() }
            $cid = [int]$r.ID
            $list += ,@{
                case_no = "$($r.CaseIdTxt)".Trim()
                source_case_id = $cid
                case_name = $name
                case_reason = $ay
                court_name = "$($r.Slfy)".Trim()
                applicant_name = $cust
                applicant_cert_no = "$($r.CustNums)".Trim()
                respondent_name = $dcust
                respondent_cert_no = "$($r.DCustNums)".Trim()
                claim_amount = (To-Num $r.Ssbd)
                facts = "$($r.Des)"
                apply_date = (To-DateStr $r.BegTime)
                materials = $(if ($matByCase.ContainsKey($cid)) { $matByCase[$cid] } else { @() })
            }
            if ($r.AddTime -gt $maxTime) { $maxTime = $r.AddTime }
        }
        $resp = Post-Json $client "$BaseUrl/api/sync/push/cases" @{ source = "合权系统"; cases = $list }
        $totalIn += $resp.inserted; $totalUpd += $resp.updated
        Log "  批次 $([int]($i/$BatchSize)+1): 推送 $($list.Count) 件（新增 $($resp.inserted)，更新 $($resp.updated)）"

        # 4. 上传材料文件本体
        if ($UploadFiles) {
            foreach ($fr in $fileRows.Rows) {
                $caseRow = $batchRows | Where-Object { [int]$_.ID -eq [int]$fr.CaseId } | Select-Object -First 1
                if ($caseRow -and (Send-MaterialFile $client "$($caseRow.CaseIdTxt)".Trim() "$($fr.Title)" "$($fr.FilePath)")) {
                    $totalFiles++
                }
            }
        }
    }

    # 5. 保存水位
    @{ last_case_time = $maxTime.ToString("yyyy-MM-dd HH:mm:ss") } |
        ConvertTo-Json | Set-Content $StateFile -Encoding UTF8
    $conn.Close()

    Log "推送完成: 新增 $totalIn，更新 $totalUpd，材料文件上传 $totalFiles 个"
} catch {
    Log "出错: $($_.Exception.Message)"
    exit 1
}
