[CmdletBinding(DefaultParameterSetName = 'Call')]
param(
    [Parameter(ParameterSetName = 'Call', Position = 0)]
    [string]$Tool = 'paints_status',
    [Parameter(ParameterSetName = 'Call')]
    [hashtable]$Arguments = @{},
    [Parameter(ParameterSetName = 'Call')]
    [string]$ArgumentsFile,
    [Parameter(Mandatory, ParameterSetName = 'Tools')]
    [switch]$ListTools,
    [Parameter(Mandatory, ParameterSetName = 'Instances')]
    [switch]$ListInstances,
    [int]$InstanceId,
    [string]$DataDir = $env:PAINTSDB_DATA_DIR
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
if (!$DataDir) { $DataDir = Join-Path $env:LOCALAPPDATA 'PaintsDB' }
$directory = Join-Path $DataDir 'instances'

function Get-InstanceFiles {
    if (!(Test-Path -LiteralPath $directory -PathType Container)) { return }
    foreach ($file in Get-ChildItem -LiteralPath $directory -File -Filter '*.json') {
        $processId = 0
        if (![int]::TryParse($file.BaseName, [ref]$processId)) { continue }
        $process = Get-Process -Id $processId -ErrorAction SilentlyContinue
        if ($process -and $process.StartTime -and $process.StartTime.ToUniversalTime() -le $file.LastWriteTimeUtc) {
            $file
        }
    }
}

function Send-Rpc($method, $parameters, $requestId) {
    $message = @{ jsonrpc = '2.0'; method = $method; params = $parameters }
    if ($null -ne $requestId) { $message.id = $requestId }
    $body = [Net.Http.StringContent]::new((ConvertTo-Json -InputObject $message -Depth 80 -Compress),
                                          [Text.Encoding]::UTF8, 'application/json')
    try {
        $response = $client.PostAsync($address, $body).GetAwaiter().GetResult()
        try {
            if (!$response.IsSuccessStatusCode) { throw "PaintsDB MCP вернул HTTP $([int]$response.StatusCode)" }
            if ($null -eq $requestId) { return }
            $reply = $response.Content.ReadAsStringAsync().GetAwaiter().GetResult() | ConvertFrom-Json
            if ($reply.jsonrpc -ne '2.0' -or $reply.id -ne $requestId) { throw 'Некорректный ответ PaintsDB MCP' }
            if ($reply.error) { throw $reply.error.message }
            return $reply.result
        } finally { $response.Dispose() }
    } finally { $body.Dispose() }
}

try {
    $files = @(Get-InstanceFiles)
    if ($ListInstances) {
        ConvertTo-Json -InputObject @($files | ForEach-Object { [int]$_.BaseName }) -Compress
        exit 0
    }
    if ($InstanceId) { $files = @($files | Where-Object BaseName -eq ([string]$InstanceId)) }
    if (!$files.Count) { throw 'Откройте PaintsDB. Для отдельного профиля укажите его каталог через -DataDir.' }
    if ($files.Count -gt 1) { throw "Открыто несколько окон PaintsDB. Передайте -InstanceId из списка $($files.BaseName -join ', ')." }
    $descriptor = Get-Content -LiteralPath $files[0].FullName -Raw -Encoding UTF8 | ConvertFrom-Json
    $port = [int]$descriptor.port
    if ($port -lt 1 -or $port -gt 65535 -or !$descriptor.token) { throw 'Некорректный файл подключения PaintsDB' }
    $address = [Uri]("http://127.0.0.1:$port/mcp")
    if ($ArgumentsFile) {
        if ($Arguments.Count) { throw 'Укажите один источник аргументов' }
        $payload = Get-Content -LiteralPath $ArgumentsFile -Raw -Encoding UTF8 | ConvertFrom-Json
    } else { $payload = $Arguments }

    Add-Type -AssemblyName System.Net.Http
    $handler = [Net.Http.HttpClientHandler]::new()
    $handler.UseProxy = $false
    $handler.AllowAutoRedirect = $false
    $client = [Net.Http.HttpClient]::new($handler)
    try {
        $client.DefaultRequestHeaders.Authorization = [Net.Http.Headers.AuthenticationHeaderValue]::new('Bearer', $descriptor.token)
        $client.DefaultRequestHeaders.Accept.ParseAdd('application/json, text/event-stream')
        $version = '2025-11-25'
        $init = Send-Rpc 'initialize' @{ protocolVersion = $version; capabilities = @{}; clientInfo = @{ name = 'paintsdb-recipes'; version = '1.0' } } 1
        if ($init.protocolVersion -ne $version) { throw 'Версия MCP приложения несовместима с навыком' }
        $client.DefaultRequestHeaders.Add('MCP-Protocol-Version', $version)
        Send-Rpc 'notifications/initialized' @{} $null
        if ($ListTools) {
            $result = Send-Rpc 'tools/list' @{} 2
            ConvertTo-Json -InputObject $result.tools -Depth 80 -Compress
        } else {
            $result = Send-Rpc 'tools/call' @{ name = $Tool; arguments = $payload } 2
            if ($result.isError) {
                [Console]::Out.WriteLine($result.content[0].text)
                exit 1
            }
            ConvertTo-Json -InputObject $result.structuredContent -Depth 80 -Compress
        }
    } finally { $client.Dispose() }
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}
exit 0
