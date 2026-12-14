# Yeep Hub v0.10.0: save the last lines of THIS console window to a text file (UTF-8, no BOM).
# Runs right after the receive .bat finishes, in the same window, before "press any key".
# The .bat itself is untouched (it still takes no arguments). ASCII only: Windows PowerShell 5
# reads .ps1 files without a BOM in the system code page.
param([string]$Out, [int]$Lines = 60)
try {
    $raw = $Host.UI.RawUI
    $width = $raw.BufferSize.Width
    $bottom = $raw.CursorPosition.Y
    if ($width -lt 1 -or $bottom -lt 0) { exit 0 }
    $top = [Math]::Max(0, $bottom - 400)
    $rect = New-Object System.Management.Automation.Host.Rectangle 0, $top, ($width - 1), $bottom
    $cells = $raw.GetBufferContents($rect)
    $rows = $cells.GetLength(0)
    $cols = $cells.GetLength(1)
    $list = New-Object System.Collections.Generic.List[string]
    for ($r = 0; $r -lt $rows; $r++) {
        $sb = New-Object System.Text.StringBuilder
        for ($c = 0; $c -lt $cols; $c++) {
            $cell = $cells[$r, $c]
            if ($cell.BufferCellType -ne [System.Management.Automation.Host.BufferCellType]::Trailing) {
                [void]$sb.Append($cell.Character)
            }
        }
        $list.Add($sb.ToString().TrimEnd())
    }
    while ($list.Count -gt 0 -and $list[$list.Count - 1] -eq '') { $list.RemoveAt($list.Count - 1) }
    $start = [Math]::Max(0, $list.Count - $Lines)
    $text = [string]::Join("`r`n", $list.GetRange($start, $list.Count - $start))
    $dir = Split-Path -Parent $Out
    if ($dir -and -not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    [System.IO.File]::WriteAllText($Out, $text, (New-Object System.Text.UTF8Encoding $false))
} catch {
    # No console (output redirected): save why, so Yeep Hub can say so. Never stop the receive window.
    try {
        [System.IO.File]::WriteAllText($Out, "(console_tail: " + $_.Exception.Message + ")",
            (New-Object System.Text.UTF8Encoding $false))
    } catch { }
}
exit 0
