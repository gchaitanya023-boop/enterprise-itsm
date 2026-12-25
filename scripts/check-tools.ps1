$tools = @{ git = '--version'; py = '--version'; node = '--version'; 'npm.cmd' = '--version'; code = '--version'; docker = '--version'; wsl = '--version' }
foreach ($name in $tools.Keys) {
  if (Get-Command $name -ErrorAction SilentlyContinue) { Write-Host "== $name"; & $name $tools[$name] }
  else { Write-Host "MISSING: $name" -ForegroundColor Red }
}
