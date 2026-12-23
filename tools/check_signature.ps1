# Check that every .exe/.dll of the bundled Python is signed by its publisher. Usage: check_signature.ps1 YeepHub-Windows.zip
param([string]$Zip)
$ErrorActionPreference = "Stop"
$tmp = Join-Path ([IO.Path]::GetTempPath()) ("yeephub-sign-" + [Guid]::NewGuid().ToString("N"))
try {
  Expand-Archive -LiteralPath $Zip -DestinationPath $tmp
  $bad = 0
  $files = Get-ChildItem (Join-Path $tmp "YeepHub\python") -Include *.exe, *.dll, *.pyd -Recurse | Where-Object { $_.FullName -notmatch "site-packages" }
  foreach ($f in $files) {
    $s = Get-AuthenticodeSignature -LiteralPath $f.FullName
    $who = if ($s.SignerCertificate) { $s.SignerCertificate.Subject } else { "-" }
    if ($s.Status -ne "Valid" -or $who -notmatch "Python Software Foundation|Microsoft") { $bad++; Write-Host "BAD  $($f.Name)  $($s.Status)  $who" }
  }
  $exe = Get-AuthenticodeSignature -LiteralPath (Join-Path $tmp "YeepHub\python\pythonw.exe")
  Write-Host "pythonw.exe: $($exe.Status)  $($exe.SignerCertificate.Subject)"
  Write-Host "$($files.Count) files, $bad bad"
  if ($bad -gt 0 -or $files.Count -lt 5) { exit 1 }
} finally { Remove-Item -Recurse -Force -LiteralPath $tmp -ErrorAction SilentlyContinue }
