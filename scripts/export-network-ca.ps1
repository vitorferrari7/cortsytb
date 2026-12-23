param(
    [string]$ServerName = 'www.youtube.com'
)

$ErrorActionPreference = 'Stop'
$taskRoot = Split-Path -Parent $PSScriptRoot
$taskDestination = Join-Path $taskRoot 'credentials\network-ca.pem'
$taskTcp = [System.Net.Sockets.TcpClient]::new($ServerName, 443)
$taskTls = [System.Net.Security.SslStream]::new($taskTcp.GetStream(), $false)
$taskChain = [System.Security.Cryptography.X509Certificates.X509Chain]::new()

try {
    # Authenticate with Windows validation BEFORE exporting any certificate.
    # No custom validation callback and no private-key export.
    $taskTls.AuthenticateAsClient($ServerName)
    $taskLeaf = [System.Security.Cryptography.X509Certificates.X509Certificate2]::new($taskTls.RemoteCertificate)
    # Match AuthenticateAsClient(host)'s default revocation policy when rebuilding
    # the already-authenticated chain for export (no additional network/CRL fetch).
    $taskChain.ChainPolicy.RevocationMode = [System.Security.Cryptography.X509Certificates.X509RevocationMode]::NoCheck
    if (-not $taskChain.Build($taskLeaf)) {
        throw 'O Windows nao validou a cadeia de certificados. Consulte o administrador da rede.'
    }
    $taskAnchor = $taskChain.ChainElements[$taskChain.ChainElements.Count - 1].Certificate
    $taskTrusted = @(
        Get-ChildItem Cert:\CurrentUser\Root
        Get-ChildItem Cert:\LocalMachine\Root
    ) | Where-Object { $_.Thumbprint -eq $taskAnchor.Thumbprint }
    if (-not $taskTrusted) {
        throw 'A autoridade raiz nao esta no repositorio de confianca do Windows.'
    }
    $taskPem = foreach ($taskElement in $taskChain.ChainElements | Select-Object -Skip 1) {
        $taskBytes = $taskElement.Certificate.Export(
            [System.Security.Cryptography.X509Certificates.X509ContentType]::Cert
        )
        '-----BEGIN CERTIFICATE-----'
        [Convert]::ToBase64String($taskBytes, [Base64FormattingOptions]::InsertLineBreaks)
        '-----END CERTIFICATE-----'
    }
    if (-not $taskPem) { throw 'Nenhuma autoridade certificadora encontrada na cadeia.' }
    New-Item -ItemType Directory -Path (Split-Path -Parent $taskDestination) -Force | Out-Null
    [IO.File]::WriteAllText($taskDestination, ($taskPem -join "`n") + "`n", [Text.Encoding]::ASCII)
    Write-Output "Certificados publicos confiaveis salvos em credentials/network-ca.pem"
    Write-Output "Autoridade raiz: $($taskAnchor.Subject)"
} finally {
    $taskChain.Dispose()
    $taskTls.Dispose()
    $taskTcp.Dispose()
}
