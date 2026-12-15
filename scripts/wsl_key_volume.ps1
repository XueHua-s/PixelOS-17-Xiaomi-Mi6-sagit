# Run from Windows PowerShell under the same account on every build.
# Keep the matching Unix helper next to this script, with LF line endings.
[CmdletBinding()]
param(
    [ValidateSet('init','open','close','status')]
    [string] $Action = 'status',
    [ValidatePattern('\A[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\z')]
    [string] $Distro = 'Ubuntu-24.04',
    [ValidatePattern('\A[a-z_][a-z0-9_-]{0,31}\z')]
    [string] $BuildUser = 'sagit'
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
if ($BuildUser -ceq 'root' -or $BuildUser -cmatch '[A-Z]') { throw 'Invalid build user.' }
$Action = $Action.ToLowerInvariant()
$wsl = Join-Path $env:SystemRoot 'System32\wsl.exe'
$helper = '/usr/local/sbin/sagit-key-volume'
$prefix = @('-d',$Distro,'-u','root','--cd','/','--exec')
$local = Join-Path $PSScriptRoot 'wsl_key_volume.sh'
$expected = (Get-FileHash -LiteralPath $local -Algorithm SHA256).Hash
$previous = $env:WSL_UTF8
$env:WSL_UTF8 = '1'
$raw = $null
$verified = $null
$inputBuffer = $null
$chars = $null
try {
    $installed = & $wsl @prefix /usr/bin/sha256sum -- $helper
    if ($LASTEXITCODE -ne 0 -or $installed -isnot [string] -or $installed -ne "$expected  $helper") {
        throw 'Install the matching trusted Linux helper as root before use.'
    }
    $state = & $wsl @prefix $helper status $BuildUser
    if ($LASTEXITCODE -ne 0 -or $state -isnot [string] -or $state -notin 'absent','closed','mapped','open') {
        throw 'Unable to verify volume state.'
    }
    if ($Action -eq 'status' -or ($Action -eq 'open' -and $state -eq 'open')) {
        Write-Output $state
        return
    }
    if ($Action -eq 'close') {
        & $wsl @prefix $helper close $BuildUser
        if ($LASTEXITCODE -ne 0) { throw 'Could not close the key volume.' }
        return
    }

    if ([Console]::InputEncoding.GetPreamble().Length) {
        throw 'Use a PowerShell console with a BOM-free input encoding.'
    }
    Add-Type -AssemblyName System.Security
    $scope = [Security.Cryptography.DataProtectionScope]::CurrentUser
    if ($Action -eq 'init') {
        if ($state -ne 'absent') { throw 'Refusing to initialize over existing data.' }
        $raw = New-Object byte[] 64
        $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
        try { $rng.GetBytes($raw) } finally { $rng.Dispose() }
        $wrapped = [Security.Cryptography.ProtectedData]::Protect($raw,$null,$scope)
        $verified = [Security.Cryptography.ProtectedData]::Unprotect($wrapped,$null,$scope)
        if (-not [Linq.Enumerable]::SequenceEqual($raw,$verified)) {
            throw 'DPAPI verification failed.'
        }
        $lines = [Convert]::ToBase64String($wrapped) + [char]10
    } else {
        if ($state -eq 'mapped') { throw 'Inspect the unmounted mapping, then close it explicitly.' }
        if ($state -ne 'closed') { throw 'No initialized key volume.' }
        $sealed = & $wsl @prefix /usr/bin/cat -- "/var/lib/sagit-signing/$BuildUser/unlock.dpapi"
        if ($LASTEXITCODE -ne 0 -or -not $sealed) { throw 'Missing DPAPI envelope.' }
        $wrapped = [Convert]::FromBase64String($sealed)
        $raw = [Security.Cryptography.ProtectedData]::Unprotect($wrapped,$null,$scope)
        if ($raw.Length -ne 64) { throw 'Unexpected unlock key length.' }
        $lines = ''
    }

    # The helper expects LF records with no BOM. Nothing sensitive in argv.
    $chars = [char[]]::new(88)
    $count = [Convert]::ToBase64CharArray($raw,0,$raw.Length,$chars,0)
    $ascii = [Text.Encoding]::ASCII
    $inputBuffer = [byte[]]::new($lines.Length + $count + 1)
    $offset = $ascii.GetBytes($lines,0,$lines.Length,$inputBuffer,0)
    $offset += $ascii.GetBytes($chars,0,$count,$inputBuffer,$offset)
    $inputBuffer[$offset] = 10
    $process = New-Object System.Diagnostics.Process
    try {
        $process.StartInfo.FileName = $wsl
        $process.StartInfo.Arguments = ($prefix + @($helper,$Action,$BuildUser)) -join ' '
        $process.StartInfo.UseShellExecute = $false
        $process.StartInfo.RedirectStandardInput = $true
        if (-not $process.Start()) { throw 'Could not start WSL.' }
        try {
            $process.StandardInput.BaseStream.Write($inputBuffer,0,$inputBuffer.Length)
        } finally {
            $process.StandardInput.Close()
        }
        $process.WaitForExit()
        if ($process.ExitCode -ne 0) { throw 'Key volume operation failed.' }
    } finally {
        $process.Dispose()
    }
} finally {
    if ($null -ne $raw) { [Array]::Clear($raw,0,$raw.Length) }
    if ($null -ne $verified) { [Array]::Clear($verified,0,$verified.Length) }
    if ($null -ne $chars) { [Array]::Clear($chars,0,$chars.Length) }
    if ($null -ne $inputBuffer) { [Array]::Clear($inputBuffer,0,$inputBuffer.Length) }
    $env:WSL_UTF8 = $previous
}
