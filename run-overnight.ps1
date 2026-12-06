# run-overnight.ps1 — runs omp one task at a time until TASKS.md is done.
# Usage (from the repo root, in PowerShell):
#   Set-ExecutionPolicy -Scope Process Bypass
#   .\run-overnight.ps1            # default max 16 runs
#   .\run-overnight.ps1 -MaxRuns 8

param([int]$MaxRuns = 16)

New-Item -ItemType Directory -Force -Path logs | Out-Null
$prompt = (Get-Content -Raw ".overnight\prompt.txt").Trim()
$stall = 0

for ($i = 1; $i -le $MaxRuns; $i++) {
    $open = @(Select-String -Path TASKS.md -Pattern '^\s*- \[ \]').Count
    if ($open -eq 0) { "All tasks finished." | Tee-Object -Append logs\runner.log; break }

    $before = (Get-FileHash TASKS.md).Hash
    $stamp  = Get-Date -Format "yyyyMMdd-HHmmss"
    "[$stamp] run $i of $MaxRuns — $open task(s) open" | Tee-Object -Append logs\runner.log

    omp -p $prompt *>&1 | Tee-Object -FilePath "logs\run-$i-$stamp.log"

    if ((Get-FileHash TASKS.md).Hash -eq $before) { $stall++ } else { $stall = 0 }
    if ($stall -ge 2) {
        "No progress in 2 runs in a row — stopping so it doesn't burn credit." |
            Tee-Object -Append logs\runner.log
        break
    }
}
"Runner ended at $(Get-Date)" | Tee-Object -Append logs\runner.log
