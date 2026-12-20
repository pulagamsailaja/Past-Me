<#
.SYNOPSIS
  End-to-end isolation test for GET /summary/week with two real Supabase accounts.

.DESCRIPTION
  Asks for two access tokens (account A and account B) without echoing them,
  calls /summary/week for each account over the last N weeks, and checks that
  no journal id ever appears in both accounts' results. Also checks that the
  API refuses a missing token and a forged one.

  Tokens are never printed, written to disk or sent anywhere but the API URL.
  See docs/isolation-test.md for the full procedure.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File tools\isolation-check.ps1 -TimeZone America/Chicago
#>
param(
  [string]$ApiUrl = "http://localhost:8000",
  [string]$TimeZone = "UTC",
  [int]$Weeks = 26
)

$ErrorActionPreference = "Stop"
$ApiUrl = $ApiUrl.TrimEnd("/")

function Read-Token([string]$label) {
  $secure = Read-Host -AsSecureString "Paste the access token for $label (input is hidden)"
  $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
  try { return ([Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)).Trim() }
  finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
}

function Get-Status([string]$url, [hashtable]$headers) {
  try {
    Invoke-RestMethod -Uri $url -Headers $headers -Method Get | Out-Null
    return 200
  } catch {
    if ($_.Exception.Response) { return [int]$_.Exception.Response.StatusCode }
    throw
  }
}

function Get-WeekIds([string]$token, [string]$start) {
  $url = "$ApiUrl/summary/week?start=$start&tz=$([uri]::EscapeDataString($TimeZone))"
  $week = Invoke-RestMethod -Uri $url -Headers @{ Authorization = "Bearer $token" } -Method Get
  $ids = New-Object System.Collections.Generic.List[string]
  foreach ($theme in $week.themes) {
    foreach ($id in $theme.entry_ids) { $ids.Add([string]$id) }
    $ids.Add([string]$theme.quote.entry_id)
    if ($theme.wrote_before) { $ids.Add([string]$theme.wrote_before.entry_id) }
  }
  return [pscustomobject]@{ Count = [int]$week.entry_count; Ids = $ids }
}

function Get-AccountIds([string]$label, [string]$token) {
  $all = New-Object 'System.Collections.Generic.HashSet[string]'
  $entries = 0
  $today = Get-Date
  for ($i = 0; $i -lt $Weeks; $i++) {
    $start = $today.AddDays(-6 - 7 * $i).ToString("yyyy-MM-dd")
    $week = Get-WeekIds $token $start
    $entries += $week.Count
    foreach ($id in $week.Ids) { [void]$all.Add($id) }
  }
  Write-Host ("  {0}: {1} journals across {2} weeks, {3} distinct entry ids returned" -f $label, $entries, $Weeks, $all.Count)
  return [pscustomobject]@{ Entries = $entries; Ids = $all }
}

$failures = 0
function Check([string]$name, [bool]$ok, [string]$detail = "") {
  if ($ok) { Write-Host "  PASS  $name" -ForegroundColor Green }
  else { Write-Host "  FAIL  $name $detail" -ForegroundColor Red; $script:failures++ }
}

Write-Host ""
Write-Host "Past Me isolation check: $ApiUrl  (time zone $TimeZone, last $Weeks weeks)"
Write-Host ""

$health = Get-Status "$ApiUrl/health" @{}
Check "API is up (/health returns 200)" ($health -eq 200) "(got $health)"
if ($health -ne 200) { exit 1 }

$tokenA = Read-Token "account A"
$tokenB = Read-Token "account B"
Check "the two tokens are different" ($tokenA -ne $tokenB) "(you pasted the same token twice)"

Write-Host ""
Write-Host "Reading each account's weeks..."
$a = Get-AccountIds "A" $tokenA
$b = Get-AccountIds "B" $tokenB
Write-Host ""

$overlap = New-Object 'System.Collections.Generic.HashSet[string]' -ArgumentList (, [string[]]$a.Ids)
$overlap.IntersectWith([string[]]$b.Ids)

Check "account A sees at least one of its journals" ($a.Entries -gt 0) "(write a journal as A inside the window first)"
Check "account B sees at least one of its journals" ($b.Entries -gt 0) "(write a journal as B inside the window first)"
Check "no entry id appears for both accounts" ($overlap.Count -eq 0) "($($overlap.Count) shared ids: $($overlap -join ', '))"

$week = "$ApiUrl/summary/week?tz=$([uri]::EscapeDataString($TimeZone))"
$noToken = Get-Status $week @{}
Check "no token is refused (401)" ($noToken -eq 401) "(got $noToken)"
$forged = Get-Status $week @{ Authorization = "Bearer forged.token.value" }
Check "a forged token is refused (401)" ($forged -eq 401) "(got $forged)"

$tokenA = $null; $tokenB = $null
Write-Host ""
if ($failures -eq 0) {
  Write-Host "ISOLATION CHECK PASSED" -ForegroundColor Green
  exit 0
}
Write-Host "ISOLATION CHECK FAILED: $failures check(s)" -ForegroundColor Red
exit 1
