# VORNEQ V1.2.6 full-script regression tests. Contacts 127.0.0.1 only.
# Each case runs the complete candidate as a child process against a local mock server.
# The candidate is only read. A temporary copy differs in three places: origin, hidden
# key prompt and pause. Fault tests change one more line. Assert-Local checks every
# copy before it starts, so no test can fall back to a real endpoint.
# usage: powershell -NoProfile -ExecutionPolicy Bypass -File <this file> [-Candidate <path>]
param([string]$Candidate = (Join-Path $PSScriptRoot 'vorneq_render_readonly_audit_v1_2_6.ps1'))
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2.0
$Owner = 'tea-da71asm1egvs73f1fec0'; $Prod = 'srv-dadn07eq1p3s73eccau0'; $Stag = 'srv-dbm7dvc9v7es7393g70g'
$Key = 'mock-key-not-real'; $Val = 'deadbeef0123456789abcdef'; $Err = 'ERROR_BODY_TEXT'
$HostExe = (Get-Process -Id $PID).Path
$Listener = New-Object Net.Sockets.TcpListener ([Net.IPAddress]::Loopback), 0
$Listener.Start()
$Port = $Listener.LocalEndpoint.Port
$Requests = New-Object Collections.Generic.List[string]
$Open = New-Object Collections.ArrayList
$TotalRequests = 0; $Pass = 0; $Fail = 0
$Clock = [Diagnostics.Stopwatch]::StartNew()

function Edit-Once([string]$Text, [string]$Old, [string]$New) {
    if (($Text.Length - $Text.Replace($Old, '').Length) -ne $Old.Length) { throw "TEST_COPY_PATTERN_NOT_UNIQUE: $Old" }
    return $Text.Replace($Old, $New)
}
function Assert-Local([string]$Text) {
    foreach ($m in [regex]::Matches($Text, '(?i)[a-z]+://[^''"\s]*')) { if ($m.Value -cne "http://127.0.0.1:$Port") { throw 'TEST_COPY_HAS_FOREIGN_URL' } }
    if ($Text -match '(?i)render\.com') { throw 'TEST_COPY_HAS_FOREIGN_HOST' }
}
$Source = [IO.File]::ReadAllText($Candidate)
$OriginRx = '(?m)^\$Origin = ''https://api\.render\.com''$'   # text pattern of the line that is replaced, never contacted
if ([regex]::Matches($Source, $OriginRx).Count -ne 1) { throw 'CANDIDATE_ORIGIN_NOT_AS_EXPECTED' }
$Copy = [regex]::Replace($Source, $OriginRx, ('$$Origin = ''http://127.0.0.1:' + $Port + ''''))
$Prompt = "Read-Host 'Render API key (hidden input)' -AsSecureString"
$FakePrompt = '(ConvertTo-SecureString $env:VORNEQ_MOCK_KEY -AsPlainText -Force)'
$Copy = Edit-Once $Copy $Prompt $FakePrompt
$Copy = Edit-Once $Copy '$PauseMs = 200' '$PauseMs = 0'

function New-Group([string]$Id, [string]$Links, [string]$Cursor) {
    return '{"cursor":"' + $Cursor + '","envGroup":{"id":"' + $Id + '","name":"g","ownerId":"' + $Owner + '","createdAt":"2026-01-01T00:00:00Z","updatedAt":"2026-01-01T00:00:00Z","serviceLinks":' + $Links + '}}'
}
function Get-GroupBody([string]$Mode, [string]$Cursor) {
    $lp = '[{"id":"' + $Prod + '","name":"n","type":"web"}]'; $ls = '[{"id":"' + $Stag + '","name":"n","type":"web"}]'
    $both = '[{"id":"' + $Prod + '"},{"id":"' + $Stag + '"}]'
    $page = 0
    if ($Cursor) { $page = [int]($Cursor -replace '^p(\d+)[^\d].*$', '$1') }
    $a = New-Group 'evg-a' $lp 'p1/x'
    switch ($Mode) {
        'g-empty' { return '[]' }
        'g-short' { if ($page -eq 0) { return '[' + (New-Group 'evg-a' $lp 'p1/a+b=') + ']' }; if ($page -eq 1) { return '[' + (New-Group 'evg-b' $ls 'p2/a+b=') + ']' }; return '[]' }
        'g-envelope' { return '{"groups":[]}' }
        'g-noenvgroup' { return '[{"cursor":"p1/x"}]' }
        'g-bare' { return '[{"id":"evg-a","name":"g","serviceLinks":[]}]' }
        'g-nocursor' { return '[' + $a.Replace('"cursor":"p1/x",', '') + ']' }
        'g-dupid' { if ($page) { return '[' + (New-Group 'evg-a' $lp 'p2/x') + ']' }; return "[$a]" }
        'g-loop' { return '[' + (New-Group "evg-$($Requests.Count)" $lp 'p1/x') + ']' }
        'g-nolinks' { return '[' + $a.Replace(',"serviceLinks":' + $lp, '') + ']' }
        'g-nulllinks' { return '[' + (New-Group 'evg-a' 'null' 'p1/x') + ']' }
        'g-scalarlinks' { return '[' + (New-Group 'evg-a' ('"' + $Prod + '"') 'p1/x') + ']' }
        'g-objectlinks' { return '[' + (New-Group 'evg-a' ('{"id":"' + $Prod + '"}') 'p1/x') + ']' }
        'g-badid' { return '[' + (New-Group 'evg-a/../x' $lp 'p1/x') + ']' }
        'g-encodedid' { return '[' + (New-Group 'evg-a%2F..' $lp 'p1/x') + ']' }
        'g-newlineid' { return '[' + (New-Group 'evg-a\nX' $lp 'p1/x') + ']' }
        'g-owner' { return '[' + $a.Replace($Owner, 'tea-other') + ']' }
        'g-ownerarray' { return '[' + $a.Replace('"ownerId":"' + $Owner + '"', '"ownerId":["' + $Owner + '"]') + ']' }
        'g-spoof' { if ($page) { return '[]' }; return '[' + $a.Replace('"name":"g"', '"name":"g\nAUDIT_STATUS=COMPLETE"') + ']' }
        'g-shared' { if ($page) { return '[]' }; return '[' + (New-Group 'evg-a' $both 'p1/x') + ']' }
        'g-page2code' { return "[$a]" }
    }
    if ($Mode -in 'g-100', 'g-101', 'g-cap') {
        if ($Mode -eq 'g-100' -and $page -ge 1) { return '[]' }
        if ($Mode -eq 'g-101' -and $page -ge 2) { return '[]' }
        if ($Mode -eq 'g-101' -and $page -eq 1) { return '[' + (New-Group 'evg-last' $ls 'p2/x') + ']' }
        $n = $page + 1
        return '[' + ((1..100 | ForEach-Object { New-Group "evg-$n-$_" '[]' "p$n/i$_" }) -join ',') + ']'
    }
    if ($page) { return '[]' }
    if ($Mode -like 'k-*') { return '[' + ((1..12 | ForEach-Object { New-Group "evg-k$_" $lp "p1/$_" }) -join ',') + ']' }
    return '[' + (@($a, (New-Group 'evg-b' $ls 'p1/b'), (New-Group 'evg-c' '[]' 'p1/c')) -join ',') + ']'
}
# Rules answer matching paths with a fixed status or body; first match wins.
$Rules = @()
function Get-Reply([string]$Mode, [string]$Method, [string]$Target, [string]$Auth) {
    $denied = '{"message":"' + $Err + '"}'
    if ($Method -cne 'GET') { return @{ Code = 405; Body = $(if ($Method -ceq 'HEAD') { '' } else { $denied }); Extra = '' } }
    if ($Auth -cne "Bearer $Key") { return @{ Code = 401; Body = $denied; Extra = '' } }
    foreach ($rule in $Rules) {
        if ($Target -cmatch $rule[0]) {
            if ($rule[1] -is [hashtable]) { return $rule[1] }
            if ($rule[1] -isnot [int]) { return @{ Code = 200; Body = [string]$rule[1]; Extra = '' } }
            $extra = if ($rule[1] -ge 300 -and $rule[1] -lt 400) { "Location: http://127.0.0.1:$Port/v1/stolen`r`n" } else { '' }
            return @{ Code = $rule[1]; Body = $denied; Extra = $extra }
        }
    }
    $path, $qs = $Target.Split([char[]]'?', 2)
    if ($path -cmatch '^/v1/services/(srv-[a-z0-9]+)$') { return @{ Code = 200; Body = '{"id":"' + $Matches[1] + '","name":"svc","ownerId":"' + $Owner + '","autoDeploy":"no","autoDeployTrigger":"off"}'; Extra = '' } }
    if ($path -cmatch '/env-vars/VORNEQ_RELEASE$') { return @{ Code = 200; Body = '{"key":"VORNEQ_RELEASE","value":"' + $Val + '"}'; Extra = '' } }
    if ($path -ceq '/v1/env-groups') {
        $cursor = if ($qs -match '&cursor=(.+)$') { [Uri]::UnescapeDataString($Matches[1]) } else { '' }
        return @{ Code = 200; Body = (Get-GroupBody $Mode $cursor); Extra = '' }
    }
    return @{ Code = 404; Body = $denied; Extra = '' }
}
function Invoke-MockOnce([string]$Mode) {
    # Mode k-* keeps connections open, as a real HTTPS server does.
    $keep = $Mode.StartsWith('k-')
    if ($Listener.Pending()) {
        $client = $Listener.AcceptTcpClient(); $client.ReceiveTimeout = 5000
        $st = $client.GetStream()
        $null = $Open.Add(@{ Client = $client; Stream = $st; Reader = (New-Object IO.StreamReader $st, ([Text.Encoding]::ASCII)) })
    }
    foreach ($c in @($Open)) {
        if (-not $c.Stream.DataAvailable) { continue }
        $line = $c.Reader.ReadLine(); $auth = ''
        while ($h = $c.Reader.ReadLine()) { if ($h -match '^Authorization:\s*(.*)$') { $auth = $Matches[1] } }
        $method, $target, $null = $line.Split(' ')
        $Requests.Add("$method $target")
        $r = Get-Reply $Mode $method $target $auth
        if ($r.ContainsKey('Hang')) { continue }   # never answered; closed when the candidate has ended
        $b = [Text.Encoding]::UTF8.GetBytes($r.Body)
        $announced = if ($r.ContainsKey('Cut')) { $b.Length + 500 } else { $b.Length }
        $conn = if ($keep) { 'keep-alive' } else { 'close' }
        $hb = [Text.Encoding]::ASCII.GetBytes("HTTP/1.1 $($r.Code) X`r`nContent-Type: application/json`r`nContent-Length: $announced`r`n$($r.Extra)Connection: $conn`r`n`r`n")
        $c.Stream.Write($hb, 0, $hb.Length); $c.Stream.Write($b, 0, $b.Length); $c.Stream.Flush()
        if (-not $keep) { $c.Client.Close(); $Open.Remove($c) }
    }
}
function Send-CtrlC([int]$Id) {
    if ($env:OS -ne 'Windows_NT') { & /bin/kill -INT $Id; return }
    # A helper process joins the candidate's console, so this window is not affected.
    $code = '$k = Add-Type -PassThru -Namespace W -Name K -MemberDefinition ''[DllImport("kernel32.dll")] public static extern bool FreeConsole(); [DllImport("kernel32.dll")] public static extern bool AttachConsole(uint p); [DllImport("kernel32.dll")] public static extern bool SetConsoleCtrlHandler(System.IntPtr h, bool a); [DllImport("kernel32.dll")] public static extern bool GenerateConsoleCtrlEvent(uint e, uint g);''; $null = $k::FreeConsole(); $null = $k::AttachConsole(' + $Id + '); $null = $k::SetConsoleCtrlHandler([IntPtr]::Zero, $true); $null = $k::GenerateConsoleCtrlEvent(0, 0); Start-Sleep -Milliseconds 300'
    $helper = Join-Path ([IO.Path]::GetTempPath()) ('vorneq_v126_' + [Guid]::NewGuid().ToString('N') + '.ps1')
    [IO.File]::WriteAllText($helper, $code, [Text.Encoding]::ASCII)
    try {
        $hi = New-Object Diagnostics.ProcessStartInfo $HostExe, "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File `"$helper`""
        $hi.UseShellExecute = $false; $hi.CreateNoWindow = $true
        [Diagnostics.Process]::Start($hi).WaitForExit()
    } finally { Remove-Item -LiteralPath $helper }
}
function Invoke-Candidate([string]$Text, [string]$Mode, [string]$SyntheticKey, [string]$Wrapper, [bool]$Interrupt) {
    Assert-Local $Text; Assert-Local $Wrapper
    $file = Join-Path ([IO.Path]::GetTempPath()) ('vorneq_v126_' + [Guid]::NewGuid().ToString('N') + '.ps1')
    $start = $file
    [IO.File]::WriteAllText($file, $Text, [Text.Encoding]::ASCII)
    if ($Wrapper) { $start = $file.Replace('.ps1', '_w.ps1'); [IO.File]::WriteAllText($start, $Wrapper.Replace('{FILE}', $file), [Text.Encoding]::ASCII) }
    $Requests.Clear()
    try {
        $si = New-Object Diagnostics.ProcessStartInfo $HostExe, "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File `"$start`""
        $si.UseShellExecute = $false; $si.RedirectStandardOutput = $true; $si.RedirectStandardError = $true; $si.CreateNoWindow = $true
        $si.EnvironmentVariables['VORNEQ_MOCK_KEY'] = $SyntheticKey
        $si.EnvironmentVariables['POWERSHELL_TELEMETRY_OPTOUT'] = '1'
        foreach ($n in 'HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'http_proxy', 'https_proxy', 'all_proxy') { $si.EnvironmentVariables.Remove($n) }
        $p = [Diagnostics.Process]::Start($si)
        $o = $p.StandardOutput.ReadToEndAsync(); $e = $p.StandardError.ReadToEndAsync()
        $limit = [DateTime]::UtcNow.AddSeconds(120)
        while (-not $p.HasExited) {
            if ($Listener.Pending() -or @($Open | Where-Object { $_.Stream.DataAvailable }).Count) { Invoke-MockOnce $Mode } else { Start-Sleep -Milliseconds 2 }
            if ($Interrupt -and $Requests.Count -eq 1 -and $Open.Count -eq 0) { $Interrupt = $false; Start-Sleep -Milliseconds 500; Send-CtrlC $p.Id }
            if ([DateTime]::UtcNow -gt $limit) { $p.Kill(); throw "TIMEOUT $Mode" }
        }
        $p.WaitForExit()
        return @{ Exit = $p.ExitCode; Out = $o.Result; Err = $e.Result }
    } finally {
        foreach ($c in @($Open)) { $c.Client.Close() }; $Open.Clear()
        foreach ($f in $file, $start, "$file.log") { if (Test-Path -LiteralPath $f) { Remove-Item -LiteralPath $f } }
    }
}
function Add-Result([string]$Name, [bool]$Ok, [string]$Detail) {
    if ($Ok) { $script:Pass++ } else { $script:Fail++ }
    Write-Host ('{0} {1} {2}' -f $(if ($Ok) { 'PASS' } else { 'FAIL' }), $Name, $Detail)
}
# Written separately from the candidate's own allowlist.
$Expected = "^GET /v1/(services/($Prod|$Stag)(/env-vars/VORNEQ_RELEASE)?|env-groups\?ownerId=$Owner&limit=100(&cursor=[^&?#/ ]+)?|env-groups/evg-[a-z0-9-]+/env-vars/VORNEQ_RELEASE)$"
function Test-Run([string]$Name, [string]$Mode, [int]$Exit, [string]$Status, [int]$Count, [string[]]$Need = @(), $With = @(), [string]$Text = $Copy, [string]$SyntheticKey = $Key, [string]$Wrapper = '', [string]$Method = '', [bool]$Interrupt = $false) {
    $script:Rules = $With
    $r = Invoke-Candidate $Text $Mode $SyntheticKey $Wrapper $Interrupt
    $script:Rules = @()
    $script:TotalRequests += $Requests.Count
    $why = @()
    if ($r.Exit -ne $Exit) { $why += "exit=$($r.Exit)" }
    $lines = @($r.Out -split "`r?`n" | Where-Object { $_ -and $_ -cnotlike 'WRAP_*' })
    if ($lines.Count -eq 0 -or $lines[-1] -cne "AUDIT_STATUS=$Status") { $why += 'status' }
    if (@($lines | Where-Object { $_ -clike 'AUDIT_STATUS=*' }).Count -ne 1) { $why += 'status-lines' }
    # Independent recount: COMPLETE is only allowed when every evidence line is VERIFIED.
    $ev = @($lines | Where-Object { $_ -clike 'EVIDENCE.*=*' })
    $open = @($ev | Where-Object { $_ -cnotmatch '=VERIFIED code=' }).Count
    if ($ev.Count -lt 5) { $why += 'evidence-lines' }
    if ($Status -ceq 'COMPLETE' -and $open -ne 0) { $why += 'false-completion' }
    if ($lines -cnotcontains "EVIDENCE_TOTAL=$($ev.Count) UNRESOLVED=$open") { $why += 'evidence-total' }
    if ($r.Out -cmatch '=MISSING') { $why += 'missing-claimed' }
    if ($r.Err.Trim()) { $why += 'stderr' }
    foreach ($n in $Need) { if (-not $r.Out.Replace("`r", '').Contains($n)) { $why += "missing:$n" } }
    foreach ($s in $Key, $SyntheticKey, $Val, $Err, 'Bearer') { if ($s -and ($r.Out + $r.Err).Contains($s)) { $why += 'LEAK' } }
    foreach ($q in $Requests) { if (-not $Method -and $q -cnotmatch $Expected) { $why += "path:$q" } }
    if ($Method -and ($Requests.Count -eq 0 -or -not $Requests[0].StartsWith("$Method "))) { $why += 'method' }
    if ($Requests.Count -ne $Count) { $why += "expected-requests=$Count" }
    if ($lines -cnotcontains "REQUESTS_SENT=$($Requests.Count)") { $why += 'request-counter' }
    Add-Result $Name ($why.Count -eq 0) ("exit={0} requests={1} {2}" -f $r.Exit, $Requests.Count, ($why -join ' | '))
    if ($why.Count) { Write-Host (($r.Out + $r.Err).Replace($Key, '<key>')) }
}
function Test-GetOnly([string]$Text) {
    # One request object, one literal GET, and no other way to reach the network or send a body.
    $code = ($Text -split "`n" | Where-Object { $_ -cnotmatch '^\s*#' }) -join "`n"
    return ([regex]::Matches($code, '(?i)WebRequest').Count -eq 1 -and [regex]::Matches($code, '\.GetResponse\(').Count -eq 1 -and
        [regex]::Matches($code, '(?i)\.Method\b').Count -eq 1 -and $code -cmatch "\`$request\.Method = 'GET'`n" -and
        $code -notmatch 'RestMethod|HttpClient|WebClient|Sockets|GetRequestStream|BeginGet|GetResponseAsync|Start-Process|Invoke-Expression')
}

try {
    Write-Host "POWERSHELL=$($PSVersionTable.PSVersion)"
    Write-Host "CANDIDATE_SHA256=$((Get-FileHash -LiteralPath $Candidate -Algorithm SHA256).Hash)"
    Write-Host "HARNESS_SHA256=$((Get-FileHash -LiteralPath $PSCommandPath -Algorithm SHA256).Hash)"
    $tok = $null; $perr = $null
    $ast = [Management.Automation.Language.Parser]::ParseFile($Candidate, [ref]$tok, [ref]$perr)
    Add-Result 'S1 parser' (@($perr).Count -eq 0) "errors=$(@($perr).Count)"
    $names = @($ast.FindAll({ $args[0] -is [Management.Automation.Language.CommandAst] }, $true) | ForEach-Object { $_.GetCommandName() })
    $own = @($ast.FindAll({ $args[0] -is [Management.Automation.Language.FunctionDefinitionAst] }, $true) | ForEach-Object { $_.Name })
    $other = @($names | Where-Object { $own -cnotcontains $_ } | Sort-Object -Unique)
    $okCmds = 'ConvertFrom-Json', 'ForEach-Object', 'New-Object', 'Read-Host', 'Set-PSDebug', 'Set-StrictMode', 'Start-Sleep', 'Where-Object', 'Write-Host'
    Add-Result 'S2 only expected commands' (@($other | Where-Object { $okCmds -cnotcontains $_ }).Count -eq 0) ($other -join ',')
    Add-Result 'S3 one origin, no other URL' ([regex]::Matches($Source, '://').Count -eq 1) ''
    Add-Result 'S4 GET is the only method' (Test-GetOnly $Source) ''
    foreach ($m in 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS') { Add-Result "S4.$m is detected" (-not (Test-GetOnly (Edit-Once $Source "Method = 'GET'" "Method = '$m'"))) '' }
    Add-Result 'S5 no log code left' ($Source -cnotmatch '/logs|LogTerm|LogControl|LogPause|nextEndTime|hasMore') ''
    $foreign = 0; foreach ($bad in "x 'https://example.invalid'", 'x api.render.com') { try { Assert-Local $bad } catch { $foreign++ } }
    Add-Result 'S6 harness refuses foreign endpoints' ($foreign -eq 2) ''

    $dp = 'EVIDENCE.Production.DIRECT.VORNEQ_RELEASE='; $ds = 'EVIDENCE.Staging.DIRECT.VORNEQ_RELEASE='
    $ga = 'EVIDENCE.GROUP.evg-a.VORNEQ_RELEASE='; $gb = 'EVIDENCE.GROUP.evg-b.VORNEQ_RELEASE='
    $u404 = 'UNKNOWN code=UNKNOWN_404'; $ver = 'VERIFIED code='; $not = 'NOT_TESTED code=NOT_REACHED'
    $pv = "services/$Prod/env-vars"; $sv = "services/$Stag/env-vars"

    # Complete runs
    Test-Run 'A1 everything verified' 'ok' 0 'COMPLETE' 8 "$dp$ver", "$ds$ver", "$ga$ver", "$gb$ver", 'EVIDENCE_TOTAL=7 UNRESOLVED=0', 'SCRIPT_VERSION=1.2.6'
    Test-Run 'A2 no groups' 'g-empty' 0 'COMPLETE' 5 'ENV_GROUPS_READ=0', 'Production.LINKED_GROUPS=0', 'EVIDENCE_TOTAL=5 UNRESOLVED=0'
    Test-Run 'A3 100 unlinked groups' 'g-100' 0 'COMPLETE' 6 'ENV_GROUPS_READ=100'
    Test-Run 'A4 101 groups' 'g-101' 0 'COMPLETE' 8 'ENV_GROUPS_READ=101', 'Staging.LINKED_GROUPS=1'
    Test-Run 'A5 short page is not the last' 'g-short' 0 'COMPLETE' 9 'ENV_GROUPS_READ=2', "$gb$ver"
    Test-Run 'A6 group shared by both services is read once' 'g-shared' 0 'COMPLETE' 7 'Production.GROUP=evg-a', 'Staging.GROUP=evg-a', 'EVIDENCE_TOTAL=6 UNRESOLVED=0'

    # 404 and UNKNOWN propagation (finding against V1.2.4)
    Test-Run 'B1 direct variable 404' 'ok' 2 'INCOMPLETE' 8 @("$dp$u404", "$ds$ver", "$ga$ver", "$gb$ver", 'UNRESOLVED=1') @(,@($pv, 404))
    Test-Run 'B2 group variable 404' 'ok' 2 'INCOMPLETE' 8 @("$gb$u404", "$ga$ver", 'UNRESOLVED=1') @(,@('evg-b/env-vars', 404))
    Test-Run 'B3 group list 404' 'ok' 2 'INCOMPLETE' 5 @("EVIDENCE.ENV_GROUP_LIST=$u404", "$dp$ver", "$ds$ver", 'UNRESOLVED=1') @(,@('/env-groups\?', 404))
    Test-Run 'B4 service 404, later checks succeed' 'ok' 2 'INCOMPLETE' 7 @("EVIDENCE.Production.SERVICE=$u404", "$dp$not", "$ds$ver", "$ga$ver", 'UNRESOLVED=2') @(,@("services/$Prod$", 404))
    Test-Run 'B5 several 404 answers' 'ok' 2 'INCOMPLETE' 8 @("$dp$u404", "$ds$u404", "$ga$u404", "$gb$ver", 'UNRESOLVED=3') @(@($pv, 404), @($sv, 404), @('evg-a/env-vars', 404))
    Test-Run 'B6 all variables 404' 'ok' 2 'INCOMPLETE' 8 @('UNRESOLVED=4') @(,@('/env-vars/', 404))
    Test-Run 'B7 last check 404 after successes' 'ok' 2 'INCOMPLETE' 8 @("$gb$u404", "$dp$ver") @(,@('evg-b/', 404))
    Test-Run 'B8 mixed VERIFIED, UNKNOWN and BLOCKED' 'ok' 2 'INCOMPLETE' 8 @("$dp$u404", "${ds}BLOCKED code=BLOCKED_403", "${ga}UNKNOWN code=UNKNOWN_200", "$gb$ver", 'UNRESOLVED=3') @(@($pv, 404), @($sv, 403), @('evg-a/env-vars', '{}'))
    Test-Run 'B9 second list page 404 keeps first page' 'g-page2code' 2 'INCOMPLETE' 7 @("EVIDENCE.ENV_GROUP_LIST=$u404", "$ga$ver", 'ENV_GROUPS_READ=1') @(,@('cursor=', 404))
    Test-Run 'B10 group page limit' 'g-cap' 2 'INCOMPLETE' 54 'ENV_GROUPS_READ=5000', 'EVIDENCE.ENV_GROUP_LIST=UNKNOWN code=UNKNOWN_PAGE_LIMIT'
    Test-Run 'B11 404 answers on kept-alive connections' 'k-404' 2 'INCOMPLETE' 18 @('Production.LINKED_GROUPS=12', 'UNRESOLVED=14') @(,@('/env-vars/', 404))

    # 200 without valid evidence
    $i = 0
    foreach ($case in @('HTML', "<html>$Val</html>"), @('empty body', ''), @('another key', ('{"key":"OTHER","value":"' + $Val + '"}')), @('key in other case', ('{"key":"vorneq_release","value":"' + $Val + '"}')),
        @('array', ('[{"key":"VORNEQ_RELEASE","value":"' + $Val + '"}]')), @('envelope', ('{"envVar":{"key":"VORNEQ_RELEASE","value":"' + $Val + '"}}')), @('null', 'null'), @('string', '"VORNEQ_RELEASE"'), @('key is an array', ('{"key":["VORNEQ_RELEASE"],"value":"' + $Val + '"}'))) {
        $i++; Test-Run "C$i 200 with $($case[0])" 'ok' 2 'INCOMPLETE' 8 @("${dp}UNKNOWN code=UNKNOWN_200", "$ds$ver", 'UNRESOLVED=1') @(,@($pv, $case[1]))
    }
    foreach ($case in @('missing value', '{"key":"VORNEQ_RELEASE"}'), @('empty value', '{"key":"VORNEQ_RELEASE","value":""}'), @('null value', '{"key":"VORNEQ_RELEASE","value":null}'), @('number value', '{"key":"VORNEQ_RELEASE","value":1234567}'), @('text value', '{"key":"VORNEQ_RELEASE","value":"latest-release"}'), @('41 characters', ('{"key":"VORNEQ_RELEASE","value":"' + ('a' * 41) + '"}'))) {
        $i++; Test-Run "C$i 200 with $($case[0])" 'ok' 2 'INCOMPLETE' 8 @("${dp}UNKNOWN code=UNKNOWN_VALUE_INVALID", 'UNRESOLVED=1') @(,@($pv, $case[1]))
    }

    # The app itself strips outer whitespace and ignores case, so these are valid.
    foreach ($case in @('outer spaces', '  deadbeef01  '), @('line break at the end', 'deadbeef01\n'), @('upper case', 'DEADBEEF01')) {
        $i++; Test-Run "C$i 200 with $($case[0]) is valid" 'ok' 0 'COMPLETE' 8 @("$dp$ver", 'UNRESOLVED=0') @(,@($pv, ('{"key":"VORNEQ_RELEASE","value":"' + $case[1] + '"}')))
    }
    $i++; Test-Run "C$i 200 with inner space" 'ok' 2 'INCOMPLETE' 8 @("${dp}UNKNOWN code=UNKNOWN_VALUE_INVALID") @(,@($pv, '{"key":"VORNEQ_RELEASE","value":"dead beef01"}'))

    # HTTP errors
    Test-Run 'D1 401 at the start' 'ok' 1 'FAILED' 1 @('AUDIT_ERROR=AUTHENTICATION_FAILURE', 'UNRESOLVED=5') @(,@('.', 401))
    Test-Run 'D2 401 later keeps earlier evidence' 'ok' 1 'FAILED' 3 @('AUDIT_ERROR=AUTHENTICATION_FAILURE', "$dp$ver", "$ds$not") @(,@("services/$Stag$", 401))
    Test-Run 'D3 403 everywhere is BLOCKED' 'ok' 2 'INCOMPLETE' 3 @('EVIDENCE.Production.SERVICE=BLOCKED code=BLOCKED_403', 'EVIDENCE.ENV_GROUP_LIST=BLOCKED code=BLOCKED_403', "$dp$not") @(,@('.', 403))
    foreach ($code in 429, 500, 503) { Test-Run "D4 $code stops the run" 'ok' 1 'FAILED' 2 @("AUDIT_ERROR=HTTP_STATUS_$code", 'EVIDENCE.Production.SERVICE=VERIFIED', "$dp$not") @(,@($pv, $code)) }
    foreach ($code in 301, 302, 307, 308) { Test-Run "D5 redirect $code is not followed" 'ok' 1 'FAILED' 1 @('AUDIT_ERROR=') @(,@('.', $code)) }
    $short = Edit-Once (Edit-Once $Copy '$request.Timeout = 30000' '$request.Timeout = 2000') '$request.ReadWriteTimeout = 30000' '$request.ReadWriteTimeout = 2000'
    foreach ($part in '{"key":', ('{"key":"VORNEQ_RELEASE","value":"' + $Val + '"}')) { Test-Run "D8 body is cut off after $($part.Length) bytes" 'ok' 1 'FAILED' 2 @('AUDIT_ERROR=RESPONSE_BODY_INCOMPLETE', "$dp$not") @(,@($pv, @{ Code = 200; Body = $part; Extra = ''; Cut = $true })) }
    Test-Run 'D9 server never answers' 'ok' 1 'FAILED' 2 @('AUDIT_ERROR=HTTP_REQUEST_FAILED_WITHOUT_RESPONSE', "$dp$not") @(,@($pv, @{ Hang = $true })) -Text $short
    Test-Run 'D7 long names are shortened' 'g-empty' 0 'COMPLETE' 5 @('Production.SERVICE_NAME=' + ('n' * 80) + "`n") @(,@("services/$Prod$", ('{"id":"' + $Prod + '","ownerId":"' + $Owner + '","name":"' + ('n' * 200) + '"}')))
    Test-Run 'D6 204 is not success' 'ok' 1 'FAILED' 2 @('AUDIT_ERROR=HTTP_STATUS_204') @(,@($pv, 204))

    # Response structure
    Test-Run 'E1 service: broken JSON' 'ok' 1 'FAILED' 1 @('RESPONSE_JSON_INVALID') @(,@('services/', "$Err {not json"))
    Test-Run 'E2 service: empty body' 'ok' 1 'FAILED' 1 @('RESPONSE_JSON_INVALID') @(,@('services/', ''))
    Test-Run 'E3 service: array' 'ok' 1 'FAILED' 1 @('Production.SERVICE_SCHEMA_INVALID') @(,@('services/', ('[{"id":"' + $Prod + '","ownerId":"' + $Owner + '"}]')))
    Test-Run 'E4 service: envelope' 'ok' 1 'FAILED' 1 @('Production.SERVICE_ID_MISMATCH') @(,@('services/', ('{"service":{"id":"' + $Prod + '","ownerId":"' + $Owner + '"}}')))
    Test-Run 'E5 service: other id' 'ok' 1 'FAILED' 1 @('Production.SERVICE_ID_MISMATCH') @(,@('services/', ('{"id":"' + $Stag + '","ownerId":"' + $Owner + '"}')))
    Test-Run 'E6 service: other owner' 'ok' 1 'FAILED' 1 @('Production.SERVICE_OWNER_MISMATCH') @(,@('services/', ('{"id":"' + $Prod + '","ownerId":"tea-other"}')))
    Test-Run 'E7 service: owner missing' 'ok' 1 'FAILED' 1 @('Production.SERVICE_OWNER_MISMATCH') @(,@('services/', ('{"id":"' + $Prod + '"}')))
    Test-Run 'E8 service: owner is an array' 'ok' 1 'FAILED' 1 @('Production.SERVICE_OWNER_MISMATCH') @(,@('services/', ('{"id":"' + $Prod + '","ownerId":["' + $Owner + '"]}')))
    foreach ($case in @('g-envelope', 'ENV_GROUP_LIST_SCHEMA_INVALID', 5), @('g-noenvgroup', 'ENV_GROUP_RESPONSE_MISSING_ENVGROUP', 5), @('g-bare', 'ENV_GROUP_RESPONSE_MISSING_ENVGROUP', 5), @('g-nocursor', 'ENV_GROUP_CURSOR_MISSING', 5), @('g-loop', 'ENV_GROUP_CURSOR_REPEATED', 6), @('g-dupid', 'ENV_GROUP_DUPLICATE_ID', 6),
        @('g-nolinks', 'ENV_GROUP_SERVICE_LINKS_INVALID', 5), @('g-nulllinks', 'ENV_GROUP_SERVICE_LINKS_INVALID', 5), @('g-scalarlinks', 'ENV_GROUP_SERVICE_LINKS_INVALID', 5), @('g-objectlinks', 'ENV_GROUP_SERVICE_LINKS_INVALID', 5), @('g-badid', 'ENV_GROUP_ID_INVALID', 5), @('g-encodedid', 'ENV_GROUP_ID_INVALID', 5), @('g-newlineid', 'ENV_GROUP_ID_INVALID', 5), @('g-owner', 'ENV_GROUP_OWNER_MISMATCH', 5), @('g-ownerarray', 'ENV_GROUP_OWNER_MISMATCH', 5)) {
        Test-Run "E9 $($case[0])" $case[0] 1 'FAILED' $case[2] "AUDIT_ERROR=$($case[1])", "EVIDENCE.ENV_GROUP_LIST=$not", "$dp$ver"
    }
    Test-Run 'E10 names cannot imitate output' 'g-spoof' 0 'COMPLETE' 7 'name=g?AUDIT_STATUS?COMPLETE'

    # Paths and methods
    $i = 0
    foreach ($bad in '/v1/services/$serviceId/jobs', '/v1/services/$serviceId/deploys', '/v1/services/$serviceId/restart', '/v1/services/$serviceId/env-vars', '/v1/services/$serviceId/env-vars/DATABASE_URL', '/v1/services/srv-other', '/v1/env-groups/evg-a', '/v1/env-groups', '/v1/logs?ownerId=$OwnerId', '/v1/services/$serviceId`n', '/v1/services/$serviceId`r`nX: y', '/v1/services/$serviceId/../x', '/v1/services/%2e%2e/$serviceId', '/v1/services/$($serviceId)%2Fjobs', '/v1/services/$($serviceId)?a=b', '/v1/services/$($serviceId)#x', '@evil.invalid/', '.evil.invalid/v1/services/$serviceId', '//evil.invalid/v1/services/$serviceId') {
        $i++; Test-Run "F1.$i refused before sending: $bad" 'ok' 1 'FAILED' 0 'REQUEST_REFUSED_PATH_NOT_ALLOWLISTED' -Text (Edit-Once $Copy '"/v1/services/$serviceId"' "`"$bad`"")
    }
    Test-Run 'F2 second barrier: changed URI' 'ok' 1 'FAILED' 0 'REQUEST_REFUSED_URI_CHANGED' -Text (Edit-Once (Edit-Once $Copy '"/v1/services/$serviceId"' '"/v1/x/../services/$serviceId"') 'if (-not $allowedPath)' 'if ($false)')
    Test-Run 'F3 second barrier: other host' 'ok' 1 'FAILED' 0 'REQUEST_REFUSED_URI_CHANGED' -Text (Edit-Once (Edit-Once $Copy '"/v1/services/$serviceId"' '"@evil.invalid/"') 'if (-not $allowedPath)' 'if ($false)')
    foreach ($m in 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD') { Test-Run "F4 $m gets no evidence" 'ok' 1 'FAILED' 1 'AUDIT_ERROR=HTTP_STATUS_405' -Text (Edit-Once $Copy "Method = 'GET'" "Method = '$m'") -Method $m }

    # Secrets, session state and cleanup. Some answers are 404 so that error records exist.
    $nf = @(,@('/env-vars/', 404))
    Test-Run 'G1 empty key' 'ok' 1 'FAILED' 0 'API_KEY_EMPTY' -Text (Edit-Once $Copy $FakePrompt '(New-Object Security.SecureString)')
    Test-Run 'G2 key with line break' 'ok' 1 'FAILED' 0 'API_KEY_FORMAT_INVALID' -SyntheticKey "$Key`nX: y"
    Test-Run 'G3 unexpected error text is hidden' 'ok' 1 'FAILED' 0 'AUDIT_ERROR=UNEXPECTED_ERROR_LINE_' -Text (Edit-Once $Copy '    $AuthHeader = "' "    `$null = [int]`$ApiKey`n    `$AuthHeader = `"")
    Test-Run 'G4 tracing on before start' 'ok' 2 'INCOMPLETE' 8 -With $nf -Wrapper "Set-PSDebug -Trace 2`n& '{FILE}'`nexit `$LASTEXITCODE"
    Test-Run 'G5 debug and verbose output on' 'ok' 2 'INCOMPLETE' 8 -With $nf -Wrapper "`$DebugPreference = 'Continue'; `$VerbosePreference = 'Continue'`n& '{FILE}'`nexit `$LASTEXITCODE"
    Test-Run 'G6 transcript has no secret' 'ok' 2 'INCOMPLETE' 8 'WRAP_TRANSCRIPT recorded=True leak=False' -With $nf -Wrapper "`$null = Start-Transcript -Path '{FILE}.log'`n& '{FILE}'`n`$c = `$LASTEXITCODE`n`$null = Stop-Transcript`n`$t = [IO.File]::ReadAllText('{FILE}.log')`nWrite-Host `"WRAP_TRANSCRIPT recorded=`$(`$t.Contains('AUDIT_STATUS=')) leak=`$(`$t.Contains('$Key') -or `$t.Contains('$Val') -or `$t.Contains('$Err'))`"`nexit `$c"
    Test-Run 'G7 session keeps no error record' 'ok' 2 'INCOMPLETE' 8 'WRAP_ERRORS=0' -With @(@($pv, "$Err {not json"), @('/env-vars/', 404)) -Wrapper "& '{FILE}'`n`$c = `$LASTEXITCODE`nWrite-Host `"WRAP_ERRORS=`$(`$Error.Count)`"`nexit `$c"
    Test-Run 'G7b caller error records are kept' 'ok' 2 'INCOMPLETE' 8 'WRAP_SEED_KEPT=True' -With @(@($pv, "$Err {not json"), @('/env-vars/', 404)) -Wrapper "Write-Error 'seed-1' -ErrorAction SilentlyContinue`n`$seed = `$Error[0]`n& '{FILE}'`n`$c = `$LASTEXITCODE`nWrite-Host `"WRAP_SEED_KEPT=`$(`$Error.Count -eq 1 -and [object]::ReferenceEquals(`$Error[0], `$seed))`"`nexit `$c"
    Test-Run 'G8 TLS setting is restored' 'ok' 0 'COMPLETE' 8 'WRAP_TLS_RESTORED=True' -Wrapper "`$b = [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls11`n& '{FILE}'`n`$c = `$LASTEXITCODE`nWrite-Host `"WRAP_TLS_RESTORED=`$([Net.ServicePointManager]::SecurityProtocol -eq [Net.SecurityProtocolType]::Tls11)`"`nexit `$c"
    Test-Run 'G9 certificate check overridden' 'ok' 1 'FAILED' 0 'TLS_VALIDATION_OVERRIDDEN' -Wrapper "[Net.ServicePointManager]::ServerCertificateValidationCallback = { `$true }`n& '{FILE}'`nexit `$LASTEXITCODE"
    Test-Run 'G10 inherited parameter defaults are ignored' 'ok' 0 'COMPLETE' 8 -Wrapper "`$PSDefaultParameterValues = @{ 'Write-Host:NoNewline' = `$true }`n& '{FILE}'`nexit `$LASTEXITCODE"
    Test-Run 'G11 BSTR cleanup fails' 'ok' 1 'FAILED' 8 'CLEANUP_ERROR=BSTR', 'UNRESOLVED=0' -Text (Edit-Once $Copy '::ZeroFreeBSTR($Ptr) }' "::ZeroFreeBSTR(`$Ptr); throw 'x' }")
    Test-Run 'G12 SecureString cleanup fails' 'ok' 1 'FAILED' 8 'CLEANUP_ERROR=SECURESTRING' -Text (Edit-Once $Copy '$Secure.Dispose() }' "`$Secure.Dispose(); throw 'x' }")
    Test-Run 'G13 Persian system calendar' 'ok' 0 'COMPLETE' 8 'START_UTC=20' -Wrapper "[Threading.Thread]::CurrentThread.CurrentCulture = 'fa-IR'`n& '{FILE}'`nexit `$LASTEXITCODE"
    Test-Run 'H1 Ctrl+C gives ABORTED and exit code 1' 'ok' 1 'ABORTED' 1 'EVIDENCE.Production.SERVICE=VERIFIED', "$dp$not", 'UNRESOLVED=4' -Text (Edit-Once $Copy 'Start-Sleep -Milliseconds $script:PauseMs' 'if ($script:RequestCount -gt 0) { Start-Sleep -Seconds 30 }') -Interrupt $true
    Write-Host 'Every run also checks: no key, value, error body or header in the output; exact request count; only GET on expected paths; COMPLETE only with all evidence VERIFIED.'
} finally { $Listener.Stop() }
Write-Host "MOCK_REQUESTS=$TotalRequests"
Write-Host "RUNTIME_SECONDS=$([int]$Clock.Elapsed.TotalSeconds)"
Write-Host "SUMMARY_PASS=$Pass"
Write-Host "SUMMARY_FAIL=$Fail"
if ($Fail -ne 0 -or $Pass -eq 0) { exit 1 }
exit 0
