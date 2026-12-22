# VORNEQ Render read-only audit V1.2.6
# This file is not authorization to run. The owner decides on every run.
# HTTPS GET only, fixed origin, exact path allowlist. No log queries.
# The final status is derived only from the evidence table: one unresolved
# mandatory item is enough to prevent COMPLETE.
# Exit codes: 0 COMPLETE, 1 FAILED or ABORTED, 2 INCOMPLETE.
# Ctrl+C can take up to 30 seconds while a request is waiting for its answer.
$PreAuditErrors = @($global:Error)   # the caller's own error records; restored at the end
Set-PSDebug -Off   # tracing would print the key when it is assigned. It is global and cannot be read back,
                   # so run this file only as its own process (powershell -NoProfile -File), never with & or dot-sourcing
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$DebugPreference = 'SilentlyContinue'
$VerbosePreference = 'SilentlyContinue'
$PSDefaultParameterValues = @{}   # inherited defaults must not change any command
Set-StrictMode -Version 2.0
$Inv = [Globalization.CultureInfo]::InvariantCulture
$Origin = 'https://api.render.com'
$OwnerId = 'tea-da71asm1egvs73f1fec0'
$Services = [ordered]@{ Production = 'srv-dadn07eq1p3s73eccau0'; Staging = 'srv-dbm7dvc9v7es7393g70g' }
$KeyName = 'VORNEQ_RELEASE'
$MaxGroupPages = 50
$PauseMs = 200
$SrvRx = '(' + (@($Services.Values | ForEach-Object { [regex]::Escape($_) }) -join '|') + ')'
$OwnRx = [regex]::Escape($OwnerId)
$Allowed = @(
"^/v1/services/$SrvRx\z",
"^/v1/services/$SrvRx/env-vars/$KeyName\z",
"^/v1/env-groups\?ownerId=$OwnRx&limit=100(&cursor=[A-Za-z0-9%._~-]{1,512})?\z",
"^/v1/env-groups/[A-Za-z0-9-]{1,64}/env-vars/$KeyName\z"
)
$Evidence = [ordered]@{}
$RequestCount = 0
$Finished = $false
$Failure = $null
$OldTls = $null
$Ptr = [IntPtr]::Zero
$Secure = $null
$ApiKey = $null
$AuthHeader = $null

function Set-Evidence([string]$Item, [string]$State, [string]$Code) {
    # MISSING is part of the vocabulary but is never set: a 404 cannot prove absence.
    if (@('VERIFIED', 'MISSING', 'UNKNOWN', 'BLOCKED', 'NOT_TESTED') -cnotcontains $State) { throw 'EVIDENCE_STATE_INVALID' }
    $script:Evidence[$Item] = @{ State = $State; Code = $Code }
}
function Set-HttpEvidence([string]$Item, [int]$Code) {
    if ($Code -eq 404) { Set-Evidence $Item 'UNKNOWN' 'UNKNOWN_404'; return }
    if ($Code -eq 403) { Set-Evidence $Item 'BLOCKED' 'BLOCKED_403'; return }
    throw "HTTP_STATUS_$Code"
}
function Get-Prop($Object, [string]$Name) {
    if ($null -eq $Object) { return $null }
    $p = $Object.PSObject.Properties[$Name]
    if ($null -eq $p) { return $null }
    return $p.Value
}
function Test-JsonObject($Value) {
    return ($null -ne $Value -and $Value.GetType().FullName -ceq 'System.Management.Automation.PSCustomObject')
}
function Get-ArrayProp($Object, [string]$Name, [string]$ErrorCode) {
    # Only a real JSON array is accepted. The comma stops PowerShell from unrolling it.
    if (-not (Test-JsonObject $Object)) { throw $ErrorCode }
    $p = $Object.PSObject.Properties[$Name]
    if ($null -eq $p -or $null -eq $p.Value -or $p.Value -isnot [System.Array]) { throw $ErrorCode }
    return ,$p.Value
}
function Get-StringProp($Object, [string]$Name, [string]$ErrorCode) {
    if (-not (Test-JsonObject $Object)) { throw $ErrorCode }
    $p = $Object.PSObject.Properties[$Name]
    if ($null -eq $p -or $p.Value -isnot [string] -or [string]::IsNullOrWhiteSpace($p.Value)) { throw $ErrorCode }
    return $p.Value
}
function Get-SafeText($Value) {
    # Names come from the API; control characters could imitate a status line.
    $t = ([string]$Value) -replace '[^\w .\-]', '?'
    if ($t.Length -gt 80) { $t = $t.Substring(0, 80) }
    return $t
}
function ConvertFrom-JsonRoot([string]$Text) {
    # The wrapper keeps arrays intact in both PowerShell versions. The parser's
    # own message can quote the response, so it is never shown.
    try {
        if ([string]::IsNullOrWhiteSpace($Text)) { throw 'empty' }
        $null = ConvertFrom-Json -InputObject $Text
        return ConvertFrom-Json -InputObject ('{"root":' + $Text + '}')
    } catch { throw 'RESPONSE_JSON_INVALID' }
}
function Get-RootObject([string]$Text, [string]$ErrorCode) {
    # Direct access keeps a one-element array an array, so it cannot pass as an object.
    $value = (ConvertFrom-JsonRoot $Text).root
    if (-not (Test-JsonObject $value)) { throw $ErrorCode }
    return $value
}
function Invoke-ReadOnlyGet([string]$Path) {
    # There is no method or host argument: callers can only choose an allowlisted path.
    # HttpWebRequest is used because Invoke-WebRequest writes the body of a failed request
    # into a running transcript. Here the body is read only for HTTP 200.
    $allowedPath = $false
    foreach ($rx in $script:Allowed) { if ($Path -cmatch $rx) { $allowedPath = $true; break } }
    if (-not $allowedPath) { throw 'REQUEST_REFUSED_PATH_NOT_ALLOWLISTED' }
    $uri = [Uri]($script:Origin + $Path)
    if ($uri.AbsoluteUri -cne ($script:Origin + $Path) -or $uri.GetLeftPart([UriPartial]::Authority) -cne $script:Origin) { throw 'REQUEST_REFUSED_URI_CHANGED' }
    Start-Sleep -Milliseconds $script:PauseMs
    $script:RequestCount++
    $response = $null
    $reader = $null
    try {
        $request = [Net.WebRequest]::CreateHttp($uri)
        $request.Method = 'GET'
        $request.AllowAutoRedirect = $false
        $request.Timeout = 30000
        $request.ReadWriteTimeout = 30000
        $request.UserAgent = 'VORNEQ-readonly-audit/1.2.6'
        $request.Accept = 'application/json'
        $request.Headers['Authorization'] = $script:AuthHeader
        try { $response = $request.GetResponse() }
        catch {
            # HTTP 4xx and 5xx arrive as a WebException that carries the response.
            $e = $_.Exception
            while ($null -ne $e -and $e -isnot [Net.WebException]) { $e = $e.InnerException }
            $response = Get-Prop $e 'Response'
        }
        if ($null -eq $response) { throw 'HTTP_REQUEST_FAILED_WITHOUT_RESPONSE' }
        $result = @{ Code = [int]$response.StatusCode; Body = $null }
        if ($result.Code -eq 200) {
            # PowerShell 5.1 accepts a body that was cut off, so the length is compared.
            $reader = New-Object IO.MemoryStream
            try { $response.GetResponseStream().CopyTo($reader) } catch { throw 'RESPONSE_BODY_INCOMPLETE' }
            if ($response.ContentLength -ge 0 -and $reader.Length -ne $response.ContentLength) { throw 'RESPONSE_BODY_INCOMPLETE' }
            $result.Body = [Text.Encoding]::UTF8.GetString($reader.ToArray()).TrimStart([char]0xFEFF)
        }
    } finally {
        if ($null -ne $reader) { $reader.Dispose() }
        if ($null -ne $response) { $response.Dispose() }
    }
    if ($result.Code -eq 401) { throw 'AUTHENTICATION_FAILURE' }
    return $result
}
function Test-Variable([string]$Item, [string]$Path) {
    $r = Invoke-ReadOnlyGet $Path
    if ($r.Code -ne 200) { Set-HttpEvidence $Item $r.Code; return }
    # HTTP 200 alone proves nothing. The body format is not documented, so anything
    # unexpected is UNKNOWN. The value is checked for its format and never printed.
    $code = 'UNKNOWN_200'
    try {
        $variable = Get-RootObject $r.Body 'ENV_VAR_RESPONSE_INVALID'
        if ((Get-StringProp $variable 'key' 'ENV_VAR_RESPONSE_INVALID') -ceq $script:KeyName) {
            $code = 'UNKNOWN_VALUE_INVALID'
            # Same rule as release_identifier() in config/health.py: outer whitespace is
            # removed and case is ignored, then 7 to 40 hexadecimal characters.
            if ((Get-StringProp $variable 'value' 'ENV_VAR_RESPONSE_INVALID').Trim() -match '^[0-9a-f]{7,40}\z') { $code = '' }
        }
    } catch { }
    if ($code -ceq '') { Set-Evidence $Item 'VERIFIED' 'KEY_AND_VALUE_FORMAT_VALID' } else { Set-Evidence $Item 'UNKNOWN' $code }
}
function Get-Groups {
    # VERIFIED only when the API returns an empty page; a short page is not assumed to be the last.
    $all = @()
    $cursor = ''
    $seenCursor = @{}
    $seenId = @{}
    for ($page = 1; $page -le $script:MaxGroupPages; $page++) {
        $path = "/v1/env-groups?ownerId=$($script:OwnerId)&limit=100"
        if ($cursor -ne '') { $path += '&cursor=' + [Uri]::EscapeDataString($cursor) }
        $r = Invoke-ReadOnlyGet $path
        if ($r.Code -ne 200) { Set-HttpEvidence 'ENV_GROUP_LIST' $r.Code; return ,$all }
        $items = Get-ArrayProp (ConvertFrom-JsonRoot $r.Body) 'root' 'ENV_GROUP_LIST_SCHEMA_INVALID'
        if ($items.Count -eq 0) { Set-Evidence 'ENV_GROUP_LIST' 'VERIFIED' 'EMPTY_LAST_PAGE'; return ,$all }
        foreach ($item in $items) {
            $group = Get-Prop $item 'envGroup'
            if (-not (Test-JsonObject $group)) { throw 'ENV_GROUP_RESPONSE_MISSING_ENVGROUP' }
            $cursor = Get-StringProp $item 'cursor' 'ENV_GROUP_CURSOR_MISSING'
            $groupId = Get-StringProp $group 'id' 'ENV_GROUP_ID_INVALID'
            if ($groupId -cnotmatch '^[A-Za-z0-9-]{1,64}\z') { throw 'ENV_GROUP_ID_INVALID' }
            if ($seenId.ContainsKey($groupId)) { throw 'ENV_GROUP_DUPLICATE_ID' }
            $seenId[$groupId] = $true
            if ((Get-StringProp $group 'ownerId' 'ENV_GROUP_OWNER_MISMATCH') -cne $script:OwnerId) { throw 'ENV_GROUP_OWNER_MISMATCH' }
            $linked = @{}
            foreach ($link in (Get-ArrayProp $group 'serviceLinks' 'ENV_GROUP_SERVICE_LINKS_INVALID')) {
                $linked[(Get-StringProp $link 'id' 'ENV_GROUP_SERVICE_LINKS_INVALID')] = $true
            }
            $all += @{ Id = $groupId; Name = (Get-SafeText (Get-Prop $group 'name')); Linked = $linked }
        }
        if ($seenCursor.ContainsKey($cursor)) { throw 'ENV_GROUP_CURSOR_REPEATED' }
        $seenCursor[$cursor] = $true
    }
    Set-Evidence 'ENV_GROUP_LIST' 'UNKNOWN' 'UNKNOWN_PAGE_LIMIT'
    return ,$all
}
try {
    foreach ($environment in $Services.Keys) {
        Set-Evidence "$environment.SERVICE" 'NOT_TESTED' 'NOT_REACHED'
        Set-Evidence "$environment.DIRECT.$KeyName" 'NOT_TESTED' 'NOT_REACHED'
    }
    Set-Evidence 'ENV_GROUP_LIST' 'NOT_TESTED' 'NOT_REACHED'
    if ($null -ne [Net.ServicePointManager]::ServerCertificateValidationCallback) { throw 'TLS_VALIDATION_OVERRIDDEN' }
    $OldTls = [Net.ServicePointManager]::SecurityProtocol
    [Net.ServicePointManager]::SecurityProtocol = $OldTls -bor [Net.SecurityProtocolType]::Tls12
    $Secure = Read-Host 'Render API key (hidden input)' -AsSecureString
    if ($null -eq $Secure -or $Secure.Length -eq 0) { throw 'API_KEY_EMPTY' }
    $Ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($Secure)
    $ApiKey = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($Ptr)
    if ($ApiKey -cnotmatch '^[A-Za-z0-9_.-]+\z') { throw 'API_KEY_FORMAT_INVALID' }
    $AuthHeader = "Bearer $ApiKey"
    Write-Host 'SCRIPT_VERSION=1.2.6'
    Write-Host "START_UTC=$([DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ', $Inv))"
    foreach ($environment in $Services.Keys) {
        $serviceId = $Services[$environment]
        $r = Invoke-ReadOnlyGet "/v1/services/$serviceId"
        if ($r.Code -ne 200) { Set-HttpEvidence "$environment.SERVICE" $r.Code; continue }
        $service = Get-RootObject $r.Body "$environment.SERVICE_SCHEMA_INVALID"
        if ((Get-StringProp $service 'id' "$environment.SERVICE_ID_MISMATCH") -cne $serviceId) { throw "$environment.SERVICE_ID_MISMATCH" }
        if ((Get-StringProp $service 'ownerId' "$environment.SERVICE_OWNER_MISMATCH") -cne $OwnerId) { throw "$environment.SERVICE_OWNER_MISMATCH" }
        Set-Evidence "$environment.SERVICE" 'VERIFIED' 'ID_AND_OWNER_MATCH'
        Write-Host "$environment.SERVICE_ID=$serviceId"
        Write-Host "$environment.SERVICE_NAME=$(Get-SafeText (Get-Prop $service 'name'))"
        Write-Host "$environment.AUTO_DEPLOY=$(Get-SafeText (Get-Prop $service 'autoDeploy'))"
        Write-Host "$environment.AUTO_DEPLOY_TRIGGER=$(Get-SafeText (Get-Prop $service 'autoDeployTrigger'))"
        Test-Variable "$environment.DIRECT.$KeyName" "/v1/services/$serviceId/env-vars/$KeyName"
    }
    $groups = Get-Groups
    Write-Host "ENV_GROUPS_READ=$($groups.Count)"
    $linkedGroups = @()
    foreach ($environment in $Services.Keys) {
        $mine = @($groups | Where-Object { $_.Linked.ContainsKey($Services[$environment]) })
        Write-Host "$environment.LINKED_GROUPS=$($mine.Count)"
        foreach ($group in $mine) {
            Write-Host "$environment.GROUP=$($group.Id) name=$($group.Name)"
            if (-not $Evidence.Contains("GROUP.$($group.Id).$KeyName")) {
                Set-Evidence "GROUP.$($group.Id).$KeyName" 'NOT_TESTED' 'NOT_REACHED'
                $linkedGroups += $group.Id
            }
        }
    }
    foreach ($groupId in $linkedGroups) { Test-Variable "GROUP.$groupId.$KeyName" "/v1/env-groups/$groupId/env-vars/$KeyName" }
    $Finished = $true
} catch {
    # Only this script's own codes are printed; any other message could quote a secret.
    $Failure = [string]$_.Exception.Message
    if ($Failure -cnotmatch '^((Production|Staging)\.)?[A-Z][A-Z0-9_]{1,80}\z') { $Failure = 'UNEXPECTED_ERROR_LINE_' + $_.InvocationInfo.ScriptLineNumber }
} finally {
    $cleanup = @()
    try { if ($Ptr -ne [IntPtr]::Zero) { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($Ptr) } } catch { $cleanup += 'BSTR' }
    try { if ($null -ne $Secure) { $Secure.Dispose() } } catch { $cleanup += 'SECURESTRING' }
    try { if ($null -ne $OldTls) { [Net.ServicePointManager]::SecurityProtocol = $OldTls } } catch { $cleanup += 'TLS_SETTING' }
    $Ptr = [IntPtr]::Zero
    $Secure = $null
    $ApiKey = $null
    $AuthHeader = $null
    $global:Error.Clear()   # records added here can quote a response; only the caller's own records come back
    foreach ($record in $PreAuditErrors) { [void]$global:Error.Add($record) }
    $unresolved = 0
    foreach ($item in $Evidence.Keys) {
        if ($Evidence[$item].State -cne 'VERIFIED') { $unresolved++ }
        Write-Host "EVIDENCE.$item=$($Evidence[$item].State) code=$($Evidence[$item].Code)"
    }
    if ($null -ne $Failure) { Write-Host "AUDIT_ERROR=$Failure" }
    foreach ($part in $cleanup) { Write-Host "CLEANUP_ERROR=$part" }
    Write-Host "REQUESTS_SENT=$RequestCount"   # calls made here; .NET may repeat a GET after a dropped connection
    Write-Host "EVIDENCE_TOTAL=$($Evidence.Count) UNRESOLVED=$unresolved"
    Write-Host 'NOTE=A_404_DOES_NOT_PROVE_THAT_THE_VARIABLE_IS_ABSENT'
    if ($null -ne $Failure -or $cleanup.Count -gt 0) { $Status = 'FAILED'; $ExitCode = 1 }
    elseif (-not $Finished) { $Status = 'ABORTED'; $ExitCode = 1 }
    elseif ($unresolved -gt 0 -or $Evidence.Count -lt 5) { $Status = 'INCOMPLETE'; $ExitCode = 2 }
    else { $Status = 'COMPLETE'; $ExitCode = 0 }
    Write-Host "AUDIT_STATUS=$Status"
    if ($Status -ceq 'ABORTED') { exit $ExitCode }   # after Ctrl+C the last line is never reached
}
exit $ExitCode
