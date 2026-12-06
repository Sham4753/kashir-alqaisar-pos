$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root 'python.exe'
$Generator = Join-Path $Root 'generate_license.py'
try {
    if (-not (Test-Path -LiteralPath $Python -PathType Leaf) -or -not (Test-Path -LiteralPath $Generator -PathType Leaf)) {
        throw 'Bundled python.exe or generate_license.py is missing.'
    }
    Add-Type -AssemblyName System.Windows.Forms
    $picker = New-Object System.Windows.Forms.OpenFileDialog
    $picker.Title = 'Select the external encrypted vendor Ed25519 private key'
    $picker.Filter = 'Encrypted PEM key (*.pem)|*.pem|All files (*.*)|*.*'
    $picker.CheckFileExists = $true
    $picker.Multiselect = $false
    try {
        if ($picker.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK) {
            Write-Host 'Cancelled. No license was issued.'
            exit 0
        }
        $selectedKey = $picker.FileName
    } finally { $picker.Dispose() }
    Write-Host 'Vendor tool only. Never include signing keys or this tool in customer packages.'
    # Python prompts for Machine ID and getpass reads the passphrase without echoing it.
    # Pass the selected path as an argument, never interpolate it into executable code.
    & $Python $Generator --private-key $selectedKey --no-pause
    if ($LASTEXITCODE -ne 0) { throw 'License was not issued. Check the error above.' }
    Write-Host 'Copy only License ID and License Key to the customer. Never share the private key or passphrase.'
    exit 0
} catch {
    Write-Error $_.Exception.Message
    exit 1
}
