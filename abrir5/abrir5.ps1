# Abre a mesma página da 99play nos perfis do Chrome (08/12/2026).
# Chamado pelo favorito "5 contas" do Chrome (link cupula5:<endereço>). Só ABRE a página: a aposta é sempre manual.
param([string]$link = "")

# perfis do Chrome com conta na 99play (nome da pasta do perfil). Tire/ponha aqui se mudar.
$PERFIS = @("Default", "Profile 1", "Profile 3", "Profile 5")  # Profile 2 (martinsdequadros) fora, 08/12

$url = [uri]::UnescapeDataString(($link -replace '^cupula5:', '').Trim('/', ' ', '"'))
# segurança: só endereço da 99play (qualquer site poderia chamar cupula5:)
if ($url -notmatch '^https://(www\.)?99play\.io(/|$|#|\?)') { exit 1 }

$chrome = "C:\Program Files\Google\Chrome\Application\chrome.exe"
if (-not (Test-Path $chrome)) { $chrome = "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe" }
foreach ($p in $PERFIS) {
    Start-Process -FilePath $chrome -ArgumentList "--profile-directory=`"$p`"", "`"$url`""
    Start-Sleep -Milliseconds 400
}
