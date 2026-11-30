# install.ps1 — requirements-cw 技能分发安装脚本
# 用法: powershell -ExecutionPolicy Bypass -File install.ps1
# 幂等：可重复执行；已安装会覆盖为包内最新版本。
# 目标宿主：OpenAI Codex（桌面版/CLI 共享 ~/.codex）、Claude Code（~/.claude）、Trae CN（~/.trae-cn，存在才装）。
# 注意：本脚本**不写 .gitignore**——设计工件与证据要随 git 跟踪（基线证据链）。

$ErrorActionPreference = 'Stop'
$SkillName = 'requirements-cw'
$Source = Join-Path $PSScriptRoot 'SKILL.md'
if (-not (Test-Path $Source)) { throw "找不到 $Source，请在技能包目录内运行。" }

$Targets = @(
    @{ Home = Join-Path $env:USERPROFILE '.codex';  Skills = 'skills'; Agents = $true },
    @{ Home = Join-Path $env:USERPROFILE '.claude'; Skills = 'skills'; Agents = $false },
    @{ Home = Join-Path $env:USERPROFILE '.trae-cn'; Skills = 'skills'; Agents = $false }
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
    $skillsDir = Join-Path $t.Home $t.Skills
    $destDir = Join-Path $skillsDir $SkillName
    New-Item -ItemType Directory -Force -Path $destDir | Out-Null
    Copy-Item -Force -Path $Source -Destination (Join-Path $destDir 'SKILL.md')
    # 附带 references / scripts / assets 资产（存在才拷）
    foreach ($asset in 'references', 'scripts', 'assets') {
        $srcAsset = Join-Path $PSScriptRoot $asset
        if (Test-Path $srcAsset) {
            Copy-Item -Force -Recurse -Path $srcAsset -Destination (Join-Path $destDir $asset)
        }
    }
    # 共享门禁注入：源 kernel/cw-gates.md（与 code-review-cw 共用的单一事实源）
    # 单一源，无降级路径：check_skill_packages.py 的 AC-04 禁止包内 references/cw-gates.md，
    # 故"包内副本"回退在此仓库形态下不可达（PL-01）。留着它只会让人以为可以靠副本兜底。
    $sharedGates = Join-Path $PSScriptRoot '..\..\kernel\cw-gates.md'
    if (-not (Test-Path $sharedGates)) {
        throw "找不到共享门禁 kernel/cw-gates.md（唯一事实源）；分发时须连同 kernel/ 一起拷贝，包内副本不再被接受。"
    }
    $destRef = Join-Path $destDir 'references'
    New-Item -ItemType Directory -Force -Path $destRef | Out-Null
    Copy-Item -Force -Path $sharedGates -Destination (Join-Path $destRef 'cw-gates.md')
    $installed += $destDir

    # AGENTS.md 常驻注入（仅 Codex）：正文读仓根单一源，与 mount.py 共用。
    if ($t.Agents) {
        $snippet = Join-Path $PSScriptRoot "..\..\references\agents-md-snippet-$SkillName.md"
        if (-not (Test-Path $snippet)) { throw "找不到 AGENTS.md 注入单一源：$snippet" }
        $section = (Get-Content -Path $snippet -Raw -Encoding UTF8).TrimEnd("`r", "`n")
        $begin = "<!-- ${SkillName}:begin -->"
        $end = "<!-- ${SkillName}:end -->"
        if (-not ($section.StartsWith($begin) -and $section.EndsWith($end))) {
            throw "注入源 marker 不完整（须 begin 开头 / end 结尾）：$snippet"
        }
        $agentsMd = Join-Path $t.Home 'AGENTS.md'
        if (Test-Path $agentsMd) {
            $content = Get-Content $agentsMd -Raw -Encoding UTF8
            $startIdx = $content.IndexOf($begin)
            $endIdx = if ($startIdx -ge 0) { $content.IndexOf($end, $startIdx) } else { -1 }
            if ($startIdx -ge 0 -and $endIdx -gt $startIdx) {
                # 字符串切片替换：避开 -replace 对替换串里 $ 与 \ 的解释
                $content = $content.Substring(0, $startIdx) + $section + $content.Substring($endIdx + $end.Length)
            } else {
                $content = $content.TrimEnd("`r", "`n") + "`n`n" + $section + "`n"
            }
        } else {
            $content = $section + "`n"
        }
        Set-Content -Path $agentsMd -Value $content -NoNewline -Encoding UTF8
    }
}

Write-Host "requirements-cw 安装完成：" -ForegroundColor Green
$installed | ForEach-Object { Write-Host "  - $_" }
Write-Host "重启对应宿主会话后生效；技能按 description 自动触发，无需每次手动选择。"
Write-Host "提示：技能运行期在 <repo>/.design/<feature>/ 落盘设计工件与证据，需保留 git 跟踪。"
