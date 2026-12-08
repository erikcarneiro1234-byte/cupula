# Abre a mesma página da 99play nos perfis do Chrome (08/12/2026).
# Chamado pelo favorito "5 contas" do Chrome (link cupula5:<endereço>). Só ABRE a página: a aposta é sempre manual.
param([string]$link = "")

# perfis do Chrome com conta na 99play (nome da pasta do perfil). Tire/ponha aqui se mudar.
$PERFIS = @("Default", "Profile 1", "Profile 3", "Profile 5")  # Profile 2 (martinsdequadros) fora, 08/12

# Sem link = chamado pela tecla Ctrl+Alt+9 (08/12: o Chrome não deixou o favorito chamar o cupula5:): copia o endereço
# da aba aberta no Chrome (Ctrl+L, Ctrl+C, Esc) e usa ele.
if (-not $link) {
    Add-Type -AssemblyName System.Windows.Forms
    Start-Sleep -Milliseconds 300  # espera soltar Ctrl+Alt+9
    $w = New-Object -ComObject WScript.Shell
    $w.SendKeys("^l"); Start-Sleep -Milliseconds 150
    $w.SendKeys("^c"); Start-Sleep -Milliseconds 200
    $w.SendKeys("{ESC}")
    $link = [System.Windows.Forms.Clipboard]::GetText()
}
Add-Content -Path "$PSScriptRoot\abrir5.log" -Value "$(Get-Date -Format s) chamado: $link"
$url = [uri]::UnescapeDataString(($link -replace '^cupula5:', '').Trim('/', ' ', '"'))
# segurança: só endereço da 99play (qualquer site poderia chamar cupula5:)
if ($url -notmatch '^https://(www\.)?99play\.io(/|$|#|\?)') { exit 1 }

$chrome = "C:\Program Files\Google\Chrome\Application\chrome.exe"
if (-not (Test-Path $chrome)) { $chrome = "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe" }
foreach ($p in $PERFIS) {
    Start-Process -FilePath $chrome -ArgumentList "--profile-directory=`"$p`"", "`"$url`""
    Start-Sleep -Milliseconds 400
}
