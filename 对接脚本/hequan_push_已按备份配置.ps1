# ============================================================
# 合权案件管理系统 → 法院立案管理后台  数据实时推送脚本
#
# 原理：直接读本机 SQL Server 的案件表 → 按【字段映射配置】转换
#       → 推送新增/变更的案件数据和材料文件到立案后台。
#       按时间水位增量推送，幂等（重复推不会产生重复案件）。
#
# 用法：powershell -NoProfile -ExecutionPolicy Bypass -File hequan_push.ps1
#       建议用 Windows 计划任务每 10 分钟跑一次（对接说明.md 有建任务命令）。
#       首次配置时先用 -Test 自检（只验证连接并预览，不推送任何数据）：
#       powershell -NoProfile -ExecutionPolicy Bypass -File hequan_push.ps1 -Test
#
# 只需修改下面【配置区】，包括字段映射，其他不用动。
#
# 【本版本】字段映射已按合权 2026-12 备份库逐列核对（Case_List/Case_Custom/
#   CustomDes/CustomDes_D/Case_FileList 全部列名实测存在），本地端到端跑通。
#   生产部署只需填配置区 1 的连接信息，配置区 2 一般无需改动。
# ============================================================
param([switch]$Test)

# ---------------- 配置区 1：连接 ----------------
# 合权数据库连接（SqlUser/SqlPass 留空则用 Windows 集成认证）
$SqlServer  = "localhost"                 # SQL Server 地址，如 localhost 或 192.168.x.x\实例名
$SqlDb      = "HeQuan"                    # 合权系统数据库名（按备份还原的库名预填，生产请与对方确认）
$SqlUser    = ""                          # SQL 登录名（留空 = 用 Windows 集成认证）
$SqlPass    = ""                          # SQL 密码

# 立案后台接口
$BaseUrl    = "http://192.168.1.100:8100" # 立案后台服务器 IP 和端口
$AdminUser  = "admin"                     # 立案后台管理员账号
$AdminPass  = "在这里填管理员密码"          # 立案后台管理员密码

# 材料文件（备份库实测路径格式：1231/Archives/2023/0705/xxx.pdf，
#   此根目录应指向包含 1231 文件夹的那个目录）
$FileRoot   = "D:\LawService"             # 合权材料文件根目录
$UploadFiles = $true                      # 是否上传材料文件本体（false 则只传案件数据）

# ---------------- 配置区 2：表名与字段映射 ----------------
# 对方系统表结构变更（升级改列名等）时，只需改这里的映射，不用改下面任何代码。
# 左边是立案后台的固定字段名（不能动），右边是对方数据库的列名（含表别名 l./c.）。
$CaseTable  = 'Case_List'                 # 案件主表
$PartyTable = 'Case_Custom'               # 当事人表
$FileTable  = 'Case_FileList'             # 材料表
$CaseIdCol  = 'ID'                        # 案件主表主键
$CaseTimeCol = 'AddTime'                  # 案件创建时间列（增量水位依据）
$PartyJoinCol = 'CaseId'                  # 当事人表关联案件主表的列
$FileCaseCol  = 'CaseId'                  # 材料表关联案件主表的列

# 当事人详情表（地址/电话/邮箱/证件号的来源，立案必填信息）
# 对方系统没有这两张表时，把表名改成 '' 即可（下方 d2./d3. 的映射也要一并删掉或置 ''）
$PartyInfoTable  = 'CustomDes'            # 申请人详情表（没有就填 ''）
$PartyInfoDTable = 'CustomDes_D'          # 被申请人详情表（没有就填 ''）
$PartyInfoCustCol  = 'CustId'             # 当事人表中指向申请人详情的列
$PartyInfoDCustCol = 'DCustId'            # 当事人表中指向被申请人详情表的列
$PartyInfoIdCol = 'ID'                    # 详情表主键

# 案件字段映射：立案后台字段 = '对方列名（l.=案件主表 c.=当事人表 d2./d3.=详情表）'
# 注意：case_no（案件编号）是必填项，其他字段对方没有的话，删掉那一行或把值改成 '' 即可，
#       后台对应栏位会显示为空，不影响同步，之后可在后台手动补录。
$FieldMap = [ordered]@{
    case_no             = 'l.CaseIdTxt'   # 案件编号（幂等键，必须有值）
    case_reason         = 'l.AyMake'      # 案由
    court_name          = 'l.Slfy'        # 受理法院
    claim_amount        = 'l.Ssbd'        # 标的金额（文本也可以，自动转数字）
    apply_date          = 'l.BegTime'     # 申请/收案日期
    facts               = 'l.Des'         # 事实描述（text 类型也可以，自动清洗）
    applicant_name      = 'c.CustName'    # 申请人/委托人名称
    applicant_cert_no   = "COALESCE(NULLIF(c.CustNums,''), d2.UNums)"   # 申请人证件号（主表空则取详情表）
    applicant_phone     = "COALESCE(NULLIF(d2.Mobile,''), d2.Phone)"    # 申请人电话（手机优先）
    applicant_address   = 'd2.Address'    # 申请人地址
    applicant_email     = 'd2.Email'      # 申请人邮箱
    respondent_name     = 'c.DCustName'   # 被申请人/对方名称
    respondent_cert_no  = "COALESCE(NULLIF(c.DCustNums,''), d3.UNums)"  # 被申请人证件号
    respondent_phone    = "COALESCE(NULLIF(d3.Mobile,''), d3.Phone)"    # 被申请人电话
    respondent_address  = 'd3.Address'    # 被申请人地址
    respondent_email    = 'd3.Email'      # 被申请人邮箱
}

# 材料字段映射：材料字段 = '对方列名'
$FileMap = [ordered]@{
    title      = 'Title'                  # 材料名称（如 起诉状/授权委托书）
    file_path  = 'FilePath'               # 文件相对路径
    file_type  = 'FileType'               # 文件类型
    file_size  = 'FileSize'               # 文件大小（字节）
}

# 案件过滤条件（WHERE 片段，用映射后的列名写，默认跳过作废案）
$CaseFilter = "l.CaseIdTxt <> '' AND l.CaseIdTxt NOT LIKE '作废%'"

# ---------------- 配置区 3：增量参数（一般不用改） ----------------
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
        $cs = "Server=$SqlServer;Database=$SqlDb;User ID=$SqlUser;Password=$SqlPass;Encrypt=False;TrustServerCertificate=True"
    } else {
        $cs = "Server=$SqlServer;Database=$SqlDb;Integrated Security=True;Encrypt=False;TrustServerCertificate=True"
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

# 心跳上报：让立案后台能看到对接是否健康（失败也报，不影响主流程）
function Send-Heartbeat($mode, $status, $msg, $casesFound, $filesUp) {
    try {
        $t = Get-Token
        $c = Get-HttpClient $t
        [void](Post-Json $c "$BaseUrl/api/sync/heartbeat" @{
            source = "合权系统"; host = "$(if ($env:COMPUTERNAME) { $env:COMPUTERNAME } else { '未知' })"
            db_server = "$SqlServer"; db_name = "$SqlDb"
            mode = $mode; status = $status
            cases_found = [int]$casesFound; files_uploaded = [int]$filesUp
            message = "$msg"
        })
    } catch {
        Log "  （心跳上报失败，不影响主流程: $($_.Exception.Message)）"
    }
}

function Send-MaterialFile($client, $caseNo, $title, $filePath) {
    try {
        $full = Join-Path $FileRoot $filePath
        if (-not (Test-Path $full -PathType Leaf)) { return $false }
        $fs = [System.IO.File]::OpenRead($full)
    } catch {
        return $false   # 路径非法或文件打不开，按跳过处理
    }
    try {
        $content = New-Object System.Net.Http.MultipartFormDataContent
        $fc = New-Object System.Net.Http.StreamContent($fs)
        $realName = [System.IO.Path]::GetFileName($full)
        # multipart 里的文件名用 ASCII 占位（避免 .NET 把中文编成 RFC2047 服务端难解析），
        # 真实中文文件名通过 file_name 表单字段传
        $content.Add($fc, "file", "upload.bin")
        $content.Add((New-Object System.Net.Http.StringContent($realName, [System.Text.Encoding]::UTF8)), "file_name")
        $content.Add((New-Object System.Net.Http.StringContent($caseNo, [System.Text.Encoding]::UTF8)), "case_no")
        $content.Add((New-Object System.Net.Http.StringContent("$title", [System.Text.Encoding]::UTF8)), "title")
        $content.Add((New-Object System.Net.Http.StringContent("$filePath", [System.Text.Encoding]::UTF8)), "source_path")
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

# 根据字段映射配置生成抽取 SQL（l.=案件主表 c.=当事人表）
function Build-CaseSql($after) {
    $selects = @("l.$CaseIdCol AS ID", "l.$CaseTimeCol AS AddTime")
    foreach ($k in $FieldMap.Keys) {
        $expr = $FieldMap[$k]
        if (-not $expr -or "$expr".Trim() -eq '') { $expr = "''" }   # 缺字段留空即可，自动填空串
        if ($k -eq 'facts') {
            # 描述字段可能是 text 类型且含换行：转 NVARCHAR 并清洗控制字符
            $selects += "REPLACE(REPLACE(REPLACE(CAST($expr AS NVARCHAR(MAX)), CHAR(13), ' '), CHAR(10), ' '), CHAR(9), ' ') AS [$k]"
        } else {
            $selects += "$expr AS [$k]"
        }
    }
    # 详情表可选：表名留空则不 JOIN（对方系统没有该表时也能跑）
    $joinD2 = ""
    if ($PartyInfoTable) {
        $joinD2 = "LEFT JOIN $PartyInfoTable d2 ON CAST(c.$PartyInfoCustCol AS VARCHAR(50)) = CAST(d2.$PartyInfoIdCol AS VARCHAR(50)) "
    }
    $joinD3 = ""
    if ($PartyInfoDTable) {
        $joinD3 = "LEFT JOIN $PartyInfoDTable d3 ON CAST(c.$PartyInfoDCustCol AS VARCHAR(50)) = CAST(d3.$PartyInfoIdCol AS VARCHAR(50)) "
    }
    $afterStr = $after.ToString("yyyy-MM-dd HH:mm:ss")
    return ("SELECT $($selects -join ', ') FROM $CaseTable l " +
            "LEFT JOIN $PartyTable c ON c.$PartyJoinCol = l.$CaseIdCol " +
            $joinD2 + $joinD3 +
            "WHERE $CaseFilter AND l.$CaseTimeCol > '$afterStr' ORDER BY l.$CaseTimeCol")
}

function Build-FileSql($ids) {
    $selects = @("$FileCaseCol AS CaseId")
    foreach ($k in $FileMap.Keys) { $selects += "$($FileMap[$k]) AS [$k]" }
    return ("SELECT $($selects -join ', ') FROM $FileTable " +
            "WHERE $FileCaseCol IN ($ids) AND $($FileMap['file_path']) <> ''")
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

    # 2. 按映射配置抽取增量案件
    $cases = Invoke-Sql $conn (Build-CaseSql $queryAfter)
    Log "增量案件: $($cases.Rows.Count) 件"

    # ===== 自检模式：只验证连接并预览，不推送、不写水位 =====
    if ($Test) {
        Log "【自检模式】不会推送任何数据"
        $show = $cases.Rows | Select-Object -First 5
        foreach ($r in $show) {
            Log "  案件示例: $($r.case_no) | $($r.applicant_name) 诉 $($r.respondent_name) | $($r.case_reason)"
        }
        if ($cases.Rows.Count -gt 5) { Log "  ... 其余 $($cases.Rows.Count - 5) 件略" }
        # 材料文件可得性检查
        if ($cases.Rows.Count -gt 0 -and $UploadFiles) {
            $ids = ($cases.Rows | ForEach-Object { [int]$_.ID }) -join ','
            $fr = Invoke-Sql $conn (Build-FileSql $ids)
            $exist = 0
            foreach ($f in $fr.Rows) {
                try {
                    if (Test-Path (Join-Path $FileRoot "$($f.file_path)") -PathType Leaf) { $exist++ }
                } catch { }   # 路径含非法字符按不存在处理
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
        Send-Heartbeat 'test' 'ok' "自检完成，增量案件 $($cases.Rows.Count) 件" $cases.Rows.Count 0
        exit 0
    }

    $token = Get-Token
    Log "立案后台登录正常"
    $client = Get-HttpClient $token

    # 3. 分批推送
    $maxTime = $watermark
    $totalIn = $totalUpd = $totalFiles = 0
    for ($i = 0; $i -lt $cases.Rows.Count; $i += $BatchSize) {
        $batchRows = $cases.Rows | Select-Object -Skip $i -First $BatchSize
        $ids = ($batchRows | ForEach-Object { [int]$_.ID }) -join ','
        # 本批案件的材料元数据
        $fileRows = Invoke-Sql $conn (Build-FileSql $ids)
        $matByCase = @{}
        foreach ($fr in $fileRows.Rows) {
            $cid = [int]$fr.CaseId
            if (-not $matByCase.ContainsKey($cid)) { $matByCase[$cid] = @() }
            $fname = [System.IO.Path]::GetFileName("$($fr.file_path)".Replace('/', '\'))
            $matByCase[$cid] += ,@{
                title = "$($fr.title)"; file_name = $fname; file_path = "$($fr.file_path)"
                file_type = "$($fr.file_type)"; file_size = [int64]$fr.file_size
            }
        }
        $list = @()
        foreach ($r in $batchRows) {
            $cust = "$($r.applicant_name)".Trim(); $dcust = "$($r.respondent_name)".Trim(); $ay = "$($r.case_reason)".Trim()
            $name = if ($cust -and $dcust) { "${cust}诉${dcust}${ay}" } elseif ($ay) { $ay } else { "$($r.case_no)".Trim() }
            $cid = [int]$r.ID
            $list += ,@{
                case_no = "$($r.case_no)".Trim()
                source_case_id = $cid
                case_name = $name
                case_reason = $ay
                court_name = "$($r.court_name)".Trim()
                applicant_name = $cust
                applicant_cert_no = "$($r.applicant_cert_no)".Trim()
                applicant_phone = "$($r.applicant_phone)".Trim()
                applicant_address = "$($r.applicant_address)".Trim()
                applicant_email = "$($r.applicant_email)".Trim()
                respondent_name = $dcust
                respondent_cert_no = "$($r.respondent_cert_no)".Trim()
                respondent_phone = "$($r.respondent_phone)".Trim()
                respondent_address = "$($r.respondent_address)".Trim()
                respondent_email = "$($r.respondent_email)".Trim()
                claim_amount = (To-Num $r.claim_amount)
                facts = "$($r.facts)"
                apply_date = (To-DateStr $r.apply_date)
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
                if ($caseRow -and (Send-MaterialFile $client "$($caseRow.case_no)".Trim() "$($fr.title)" "$($fr.file_path)")) {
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
    Send-Heartbeat 'run' 'ok' "推送完成: 新增 $totalIn，更新 $totalUpd，材料文件 $totalFiles 个" $cases.Rows.Count $totalFiles
} catch {
    Log "出错: $($_.Exception.Message)"
    Send-Heartbeat 'run' 'fail' $_.Exception.Message 0 0
    exit 1
}
