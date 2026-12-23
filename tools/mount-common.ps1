# Portable mount entrypoint for cw-alm.
# Delegates to tools/mount.py; accepts both positional `check`/`apply` and
# `--check`/`--apply` flags, plus shared `--config`/`--hosts-config` args.
$ErrorActionPreference = 'Stop'

$localMount = Join-Path $PSScriptRoot 'mount.py'
$argv = @($args)
$forward = @()
for ($i = 0; $i -lt $argv.Count; $i++) {
    $arg = [string] $argv[$i]
    if ($arg -eq 'check') { $forward += '--check' }
    elseif ($arg -eq 'apply') { $forward += '--apply' }
    elseif ($arg -in @('--config', '--hosts-config')) { $i++ }
    else { $forward += $arg }
}
& python $localMount @forward
$code = $LASTEXITCODE
if ($null -eq $code) { $code = 2 }
exit $code
