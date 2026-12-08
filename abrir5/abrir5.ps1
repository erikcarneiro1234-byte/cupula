# Abre a mesma página da 99play nos perfis do Chrome (08/12/2026).
# Chamado pelo favorito "5 contas" do Chrome (link cupula5:<endereço>). Só ABRE a página: a aposta é sempre manual.
param([string]$link = "")

# perfis do Chrome com conta na 99play (nome da pasta do perfil). Tire/ponha aqui se mudar.
$PERFIS = @("Default", "Profile 1", "Profile 3", "Profile 5")  # Profile 2 (martinsdequadros) fora, 08/12

# Sem link = chamado pela tecla Ctrl+Alt+9 (08/12: o Chrome não deixou o favorito chamar o cupula5:): copia o endereço
# da aba aberta no Chrome (Ctrl+L, Ctrl+C, Esc) e usa ele.
if (-not $link) {
    # lê a barra de endereço da janela do Chrome que está na frente (acessibilidade do Windows; o Ctrl+L/Ctrl+C por
    # SendKeys não chegava no Chrome com o Ctrl+Alt ainda apertado)
    Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
    Add-Type -Namespace W -Name U -MemberDefinition '[DllImport("user32.dll")] public static extern System.IntPtr GetForegroundWindow();'
    try {
        $jan = [System.Windows.Automation.AutomationElement]::FromHandle([W.U]::GetForegroundWindow())
        $cond = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::Edit)
        foreach ($ed in $jan.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond)) {
            $v = $ed.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).Current.Value
            if ($v -match '99play\.io') { $link = $v; break }
        }
    } catch { Add-Content -Path "$PSScriptRoot\abrir5.log" -Value "$(Get-Date -Format s) erro: $_" }
    if ($link -and $link -notmatch '^https?://') { $link = "https://$link" }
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
