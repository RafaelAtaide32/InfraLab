$ErrorActionPreference = 'Stop'
$previousUmask = $null
$Root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$LogDir = Join-Path $PSScriptRoot 'logs'
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$Log = Join-Path $LogDir ("operacao-{0}.log" -f (Get-Date -Format yyyyMMdd))
if (-not (Test-Path -LiteralPath $Log -PathType Leaf)) {
  $stream = [System.IO.File]::Open($Log,[System.IO.FileMode]::CreateNew,[System.IO.FileAccess]::Write,[System.IO.FileShare]::ReadWrite)
  $stream.Dispose()
}
$acl = Get-Acl -LiteralPath $LogDir
$acl.SetAccessRuleProtection($true,$false)
$currentSid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User
$rule = [System.Security.AccessControl.FileSystemAccessRule]::new($currentSid,'FullControl','ContainerInherit,ObjectInherit','None','Allow')
$acl.SetAccessRule($rule)
Set-Acl -LiteralPath $LogDir -AclObject $acl
$fileAcl = Get-Acl -LiteralPath $Log
$fileAcl.SetAccessRuleProtection($true,$false)
$fileAcl.SetAccessRule($rule)
Set-Acl -LiteralPath $Log -AclObject $fileAcl
function Write-Log([string]$Text) {
  $line = "{0:o} {1}" -f (Get-Date), $Text
  Add-Content -LiteralPath $Log -Value $line
  Write-Output $line
}
function Invoke-Docker([string[]]$Arguments) {
  & docker @Arguments
  if ($LASTEXITCODE -ne 0) { throw "Docker Compose retornou $LASTEXITCODE." }
}
function Invoke-Phase([string]$Directory, [string[]]$Arguments) {
  Push-Location (Join-Path $Root $Directory)
  try { & ./lab @Arguments; if ($LASTEXITCODE -ne 0) { throw "Falha em $Directory." } }
  finally { Pop-Location }
}
function Wait-Service([string]$Project, [string]$Service) {
  $until = (Get-Date).AddMinutes(3)
  do {
    $ids = & docker ps -q --filter "label=com.docker.compose.project=$Project" --filter "label=com.docker.compose.service=$Service"
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao consultar Docker.' }
    if ($ids) {
      $ready = $true
      foreach ($id in $ids) {
        $state = & docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' $id
        if ($state -notin @('healthy','running')) { $ready = $false }
      }
      if ($ready) { return }
    }
    Start-Sleep -Seconds 2
  } while ((Get-Date) -lt $until)
  throw "Prontidão excedeu o limite: $Project/$Service"
}
function Show-Health {
  foreach ($project in @('infralab-fase01','infralab-fase03','infralab-fase04','infralab-chamados')) {
    Invoke-Docker @('ps','-a','--filter',"label=com.docker.compose.project=$project",'--format','table {{.Names}}\t{{.Status}}')
  }
  foreach ($port in @(8080,8081,8082,3000)) {
    try { $r = Invoke-WebRequest -Uri "http://127.0.0.1:$port/" -TimeoutSec 5 -UseBasicParsing; Write-Log "HTTP $port $($r.StatusCode)" }
    catch { Write-Log "HTTP $port indisponível" }
  }
}
function Start-All {
  Invoke-Phase 'fases/02-rede-dns' @('up')
  Invoke-Phase 'fases/03-monitoramento' @('up')
  foreach ($service in @('postgres','server','web','grafana')) { Wait-Service 'infralab-fase03' $service }
  Invoke-Phase 'fases/04-glpi' @('up')
  foreach ($service in @('db','glpi')) { Wait-Service 'infralab-fase04' $service }
  Invoke-Phase 'fases/04-glpi' @('integrate')
  Wait-Service 'infralab-chamados' 'sync'
  Show-Health
}
function Stop-All {
  Invoke-Phase 'fases/04-glpi' @('bridge-stop')
  Invoke-Phase 'fases/04-glpi' @('stop')
  Invoke-Phase 'fases/03-monitoramento' @('stop')
  Invoke-Phase 'fases/02-rede-dns' @('stop')
}
function Report {
  Show-Health
  Invoke-Docker @('stats','--no-stream')
  Invoke-Docker @('system','df')
  Get-PSDrive -PSProvider FileSystem | Format-Table Name,Used,Free
  Push-Location $Root
  try { Get-ChildItem -Directory -Recurse -Filter backups -ErrorAction SilentlyContinue | ForEach-Object {
    Get-ChildItem $_.FullName -Filter 'infralab-*.tar.gz' | ForEach-Object {
      '{0} {1} bytes' -f $_.FullName,$_.Length
    }
  } } finally { Pop-Location }
  Push-Location (Join-Path $Root 'fases/05-backup-recuperacao')
  try { & ./lab verify; if ($LASTEXITCODE -ne 0) { throw 'Verificação de backup falhou.' } }
  finally { Pop-Location }
}
function Diagnose {
  Show-Health
  foreach ($name in @('infralab-fase01-nginx-1','infralab-fase01-coredns-1','infralab-fase03-postgres-1','infralab-fase03-server-1','infralab-fase03-web-1','infralab-fase03-grafana-1','infralab-fase04-db-1','infralab-fase04-glpi-1','infralab-chamados-sync-1')) {
    & docker logs --tail 30 $name 2>&1 |
      ForEach-Object {
        $_ -replace '(?i)(authorization[=: ]+).*','$1[REDACTED]' -replace '(?i)((?:password|token|secret)[=: ]+|Bearer +)[^ ,;]+','$1[REDACTED]'
      } |
      Add-Content -LiteralPath $Log
  }
}
try {
  if ($env:DOCKER_CLI_HINTS) { $env:DOCKER_CLI_HINTS = 'false' }
  switch ($args[0]) {
    'logs-init' { Write-Log 'Inicialização de logs concluída' }
    'up' { Start-All }
    'down' { Stop-All }
    'health' { Show-Health }
    'report' { Report }
    'diagnose' { Diagnose }
    default { throw 'Uso: ./lab.ps1 logs-init|up|down|health|report|diagnose' }
  }
  Write-Log "ação=$($args[0]) status=ok"
} catch {
  Write-Log "ação=$($args[0]) status=erro tipo=$($_.Exception.GetType().Name)"
  throw
}
