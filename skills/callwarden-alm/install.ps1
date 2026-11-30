# install.ps1 — callwarden-alm 技能分发安装脚本
# 用法: powershell -ExecutionPolicy Bypass -File install.ps1
# 幂等：可重复执行；已安装会覆盖为包内最新版本。
# 目标宿主：OpenAI Codex（桌面版/CLI 共享 ~/.codex）、Claude Code（~/.claude）、Trae CN（~/.trae-cn，存在才装）。
# 角色文件与派工规程的单一源在 ../../experts/callwarden-alm/，安装期投影到 references/，包内不留副本。

$ErrorActionPreference = 'Stop'
$SkillName = 'callwarden-alm'
$Source = Join-Path $PSScriptRoot 'SKILL.md'
if (-not (Test-Path $Source)) { throw "找不到 $Source，请在技能包目录内运行。" }

$ExpertRoot = Join-Path $PSScriptRoot '..\..\experts\callwarden-alm'
if (-not (Test-Path $ExpertRoot)) { throw "找不到角色包源：$ExpertRoot" }
$SharedGates = Join-Path $PSScriptRoot '..\..\kernel\cw-gates.md'
if (-not (Test-Path $SharedGates)) {
    throw "找不到共享门禁 kernel/cw-gates.md（唯一事实源）；分发时须连同 kernel/ 与 experts/ 一起拷贝。"
}
$Protocol = Join-Path $ExpertRoot 'docs\dispatch-protocol.md'
if (-not (Test-Path $Protocol)) { throw "找不到派工规程：$Protocol" }

$Targets = @(
    @{ Home = Join-Path $env:USERPROFILE '.codex';   Skills = 'skills' },
    @{ Home = Join-Path $env:USERPROFILE '.claude';  Skills = 'skills' },
    @{ Home = Join-Path $env:USERPROFILE '.trae-cn'; Skills = 'skills' }
)

function Test-TraeInstalled {
    # 只认目录存在会误判空壳（如 ~/.codex 只有一个隐藏标记文件）。
    # Trae 自身写入的配置文件任一存在，才算真实初始化过。
    $markers = 'argv.json', 'plugin-config.json', 'installed-plugins.json'
    foreach ($m in $markers) {
        if (Test-Path (Join-Path $env:USERPROFILE '.trae-cn' $m)) { return $true }
    }
    return $false
}

$installed = @()
foreach ($t in $Targets) {
    # Trae 未真实安装则跳过；codex / claude 为主分发目标，目录不存在则创建。
    if ($t.Home -like '*\.trae-cn' -and -not (Test-TraeInstalled)) { continue }
    $destDir = Join-Path (Join-Path $t.Home $t.Skills) $SkillName
    $destRef = Join-Path $destDir 'references'
    New-Item -ItemType Directory -Force -Path $destRef | Out-Null
    Copy-Item -Force -Path $Source -Destination (Join-Path $destDir 'SKILL.md')
    Copy-Item -Force -Path $SharedGates -Destination (Join-Path $destRef 'cw-gates.md')
    Copy-Item -Force -Path (Join-Path $ExpertRoot 'agents\*.md') -Destination $destRef
    Copy-Item -Force -Path $Protocol -Destination (Join-Path $destRef 'dispatch-protocol.md')
    $installed += $destDir
}

Write-Host "callwarden-alm 安装完成：" -ForegroundColor Green
$installed | ForEach-Object { Write-Host "  - $_" }
Write-Host "重启对应宿主会话后生效；角色技能按 description 触发。"
