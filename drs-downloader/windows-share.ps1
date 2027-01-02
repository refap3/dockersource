<#
Prepares the folder on the Windows server that drs-downloader copies its MP3s to.
Run it on the server itself, in PowerShell as administrator:

  powershell -ExecutionPolicy Bypass -File windows-share.ps1                       test phase
  powershell -ExecutionPolicy Bypass -File windows-share.ps1 -Folder T:\tempWMrecordaRECORDINGS     afterwards

It creates the folder if needed, lets Everyone read, write and delete in it, and
shares it as \\server\DRSdownloads. The share name stays the same when the folder
changes, so the downloader needs no change. Files already copied are not moved.

"Everyone" means every account of the domain. Windows still asks for a user name
and password. -NewAccount drsshare creates an ordinary domain account for that, so
no administrator password has to be kept on the downloader's machine.
#>
#Requires -Version 4
#Requires -RunAsAdministrator
param(
    [string]$Folder = 'T:\tempWMrecordaRECORDINGS\DRS-Test',
    [string]$ShareName = 'DRSdownloads',
    [string]$NewAccount = ''
)
$ErrorActionPreference = 'Stop'
$mark = 'Created by drs-downloader windows-share.ps1'

$parent = Split-Path $Folder -Parent
if (-not (Test-Path -LiteralPath $parent)) { throw "$parent does not exist on this computer. Is this the right server?" }
if (-not (Test-Path -LiteralPath $Folder)) { New-Item -ItemType Directory -Path $Folder | Out-Null }
$Folder = (Get-Item -LiteralPath $Folder).FullName.TrimEnd('\')

# The name of "Everyone" depends on the language of Windows, its number does not
$sid = New-Object System.Security.Principal.SecurityIdentifier 'S-1-1-0'
$everyone = $sid.Translate([System.Security.Principal.NTAccount]).Value

$old = Get-SmbShare -Name $ShareName -ErrorAction SilentlyContinue
if ($old -and $old.Description -ne $mark) {
    throw "There already is another share named $ShareName, for $($old.Path). Choose another name with -ShareName."
}

# (OI)(CI)M: modify, also for everything inside. Existing permissions stay.
& icacls.exe $Folder /grant '*S-1-1-0:(OI)(CI)M' | Out-Null
if ($LASTEXITCODE -ne 0) { throw "icacls could not change the permissions of $Folder" }

if ($old -and $old.Path.TrimEnd('\') -ne $Folder) {
    Write-Host "The share pointed to $($old.Path) until now."
    Remove-SmbShare -Name $ShareName -Force
    $old = $null
}
if (-not $old) {
    New-SmbShare -Name $ShareName -Path $Folder -ChangeAccess $everyone -Description $mark | Out-Null
}

if ($NewAccount) {
    Import-Module ActiveDirectory
    $password = Read-Host "Password for the new account $NewAccount" -AsSecureString
    New-ADUser -Name $NewAccount -SamAccountName $NewAccount -AccountPassword $password -Enabled $true `
        -PasswordNeverExpires $true -CannotChangePassword $true -Description 'drs-downloader: copies MP3s to the share'
}

$address = Get-NetIPAddress -AddressFamily IPv4 |
    Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' } | ForEach-Object { $_.IPAddress }
Write-Host ""
Write-Host "Done. $Folder is shared. For install.sh:"
foreach ($a in $address) { Write-Host "  Share:   //$a/$ShareName" }
Write-Host "  Domain:  $env:USERDOMAIN"
if ($NewAccount) { Write-Host "  User:    $NewAccount" }
