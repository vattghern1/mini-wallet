$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$bin = Join-Path $repo '.local/bin'
$downloads = Join-Path $repo '.local/downloads'
New-Item -ItemType Directory -Force -Path $bin, $downloads | Out-Null

function Get-VerifiedDownload($Url, $ChecksumUrl, $File) {
    Invoke-WebRequest -Uri $Url -OutFile $File
    Invoke-WebRequest -Uri $ChecksumUrl -OutFile "$File.sha256"
    $checksum = (Get-Content -Raw -LiteralPath "$File.sha256").Trim().Split()[0]
    if ($checksum -notmatch '^[a-fA-F0-9]{64}$' -or
        (Get-FileHash -LiteralPath $File -Algorithm SHA256).Hash -ne $checksum) {
        throw "SHA-256 verification failed for $File"
    }
}

$kindUrl = 'https://github.com/kubernetes-sigs/kind/releases/download/v0.30.0/kind-windows-amd64'
$kindFile = Join-Path $downloads 'kind.exe'
Get-VerifiedDownload $kindUrl "$kindUrl.sha256sum" $kindFile
Copy-Item -LiteralPath $kindFile -Destination $bin

$helmUrl = 'https://get.helm.sh/helm-v3.19.0-windows-amd64.zip'
$helmZip = Join-Path $downloads 'helm.zip'
Get-VerifiedDownload $helmUrl "$helmUrl.sha256sum" $helmZip
Expand-Archive -LiteralPath $helmZip -DestinationPath $downloads -Force
Copy-Item -LiteralPath (Join-Path $downloads 'windows-amd64/helm.exe') -Destination $bin

$kubectlUrl = 'https://dl.k8s.io/release/v1.34.1/bin/windows/amd64/kubectl.exe'
$kubectlFile = Join-Path $downloads 'kubectl.exe'
Get-VerifiedDownload $kubectlUrl "$kubectlUrl.sha256" $kubectlFile
Copy-Item -LiteralPath $kubectlFile -Destination $bin

Write-Output "Installed helm, kind and kubectl in $bin"
