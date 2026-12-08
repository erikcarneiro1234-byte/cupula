# Abre a mesma página da 99play nos perfis do Chrome (08/12/2026). Só ABRE a página: a aposta é sempre manual.
# Tecla Ctrl+Alt+9 (atalho "99play 4 contas" no Menu Iniciar) -> sem argumento: pega o endereço da janela do Chrome
# mais recente que está na 99play. Com argumento (cupula5:<endereço>): usa ele.
param([string]$link = "")

# perfis do Chrome com conta na 99play (nome da pasta do perfil). Tire/ponha aqui se mudar.
$PERFIS = @("Default", "Profile 1", "Profile 3", "Profile 5")  # Profile 2 (martinsdequadros) fora, 08/12
$LOG = "$PSScriptRoot\abrir5.log"
$chrome = "C:\Program Files\Google\Chrome\Application\chrome.exe"
if (-not (Test-Path $chrome)) { $chrome = "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe" }

if (-not $link) {
    # A tecla joga o foco na barra de tarefas (janela da frente = Shell_TrayWnd), então não dá para usar a "janela da
    # frente": percorre as janelas do Chrome do Google (não o Mimic) da mais recente para a mais antiga (ordem Z) e
    # lê a barra de endereço pela acessibilidade do Windows. A 1ª que estiver na 99play vale.
    Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
    Add-Type -Namespace W -Name U -MemberDefinition @'
[DllImport("user32.dll")] public static extern System.IntPtr GetTopWindow(System.IntPtr h);
[DllImport("user32.dll")] public static extern System.IntPtr GetWindow(System.IntPtr h, uint cmd);
[DllImport("user32.dll")] public static extern bool IsWindowVisible(System.IntPtr h);
[DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(System.IntPtr h, out uint pid);
[DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetClassName(System.IntPtr h, System.Text.StringBuilder s, int n);
'@
    $pids = @{}
    Get-Process chrome -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $chrome } | ForEach-Object { $pids[[uint32]$_.Id] = 1 }
    $cond = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::Edit)
    $h = [W.U]::GetTopWindow([IntPtr]::Zero)
    $n = 0
    while ($h -ne [IntPtr]::Zero -and -not $link -and $n -lt 2000) {
        $n++
        $sb = New-Object System.Text.StringBuilder 64
        [void][W.U]::GetClassName($h, $sb, 64)
        $procId = [uint32]0
        [void][W.U]::GetWindowThreadProcessId($h, [ref]$procId)
        if ($sb.ToString() -eq "Chrome_WidgetWin_1" -and [W.U]::IsWindowVisible($h) -and $pids.ContainsKey($procId)) {
            try {
                $jan = [System.Windows.Automation.AutomationElement]::FromHandle($h)
                foreach ($ed in $jan.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond)) {
                    $v = $ed.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).Current.Value
                    if ($v -match '99play\.io') { $link = $v; break }
                }
            } catch {}
        }
        $h = [W.U]::GetWindow($h, 2)  # GW_HWNDNEXT
    }
    if ($link -and $link -notmatch '^https?://') { $link = "https://$link" }
}
Add-Content -Path $LOG -Value "$(Get-Date -Format s) chamado: $link"
$url = [uri]::UnescapeDataString(($link -replace '^cupula5:', '').Trim('/', ' ', '"'))
# segurança: só endereço da 99play
if ($url -notmatch '^https://(www\.)?99play\.io(/|$|#|\?)') { exit 1 }

foreach ($p in $PERFIS) {
    Start-Process -FilePath $chrome -ArgumentList "--profile-directory=`"$p`"", "`"$url`""
    Start-Sleep -Milliseconds 400
}
