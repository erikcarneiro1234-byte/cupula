# Abre a mesma página da 99play nos perfis do Chrome (08/12/2026). Só ABRE a página: a aposta é sempre manual.
# Tecla Ctrl+Alt+9 (atalho "99play 4 contas" no Menu Iniciar) -> sem argumento: pega o endereço da janela do Chrome
# mais recente que está na 99play. Com argumento (cupula5:<endereço>): usa ele.
param([string]$link = "")

# perfis do Chrome com conta na 99play (nome da pasta do perfil). Tire/ponha aqui se mudar.
# Default = seu Chrome principal: é de onde você aperta a tecla, já está na aba (08/12). Profile 2 (martinsdequadros) fora.
$PERFIS = @("Profile 1", "Profile 3", "Profile 5")
# br365 (08/12): só Bianca (Profile 3) e Nexell (Profile 1)
$PERFIS_BR365 = @("Profile 1", "Profile 3")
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
[DllImport("user32.dll")] public static extern bool IsIconic(System.IntPtr h);
[DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(System.IntPtr h, out uint pid);
[DllImport("user32.dll")] public static extern System.IntPtr GetForegroundWindow();
[DllImport("user32.dll")] public static extern bool ShowWindow(System.IntPtr h, int c);
[DllImport("user32.dll")] public static extern bool SetForegroundWindow(System.IntPtr h);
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
        # 09/12: janela MINIMIZADA fica de fora (as da br365/99play que a própria tecla abriu e minimizou nos outros perfis
        # vinham antes da sua aba e abriam a casa errada)
        if ($sb.ToString() -eq "Chrome_WidgetWin_1" -and [W.U]::IsWindowVisible($h) -and -not [W.U]::IsIconic($h) -and $pids.ContainsKey($procId)) {
            try {
                $jan = [System.Windows.Automation.AutomationElement]::FromHandle($h)
                foreach ($ed in $jan.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond)) {
                    $v = $ed.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).Current.Value
                    if ($v -match '(99play|br365)\.(io|me|com|bet)\b') { $link = $v; $orig = $h; break }  # 10/12: 99play.io -> 99play.me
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
if ($url -notmatch '^https://(www\.)?(99play|br365)\.(io|me|com|bet)(/|$|#|\?)') { exit 1 }
if ($url -match '^https://(www\.)?br365\.') { $PERFIS = $PERFIS_BR365 }

# abre sem ficar na frente: cada janela que o Chrome trouxer para a frente é minimizada na hora e, no fim, a sua
# janela principal volta para a frente
foreach ($p in $PERFIS) {
    Start-Process -FilePath $chrome -ArgumentList "--profile-directory=`"$p`"", "`"$url`""
    for ($i = 0; $orig -and $i -lt 15; $i++) {
        Start-Sleep -Milliseconds 100
        $fg = [W.U]::GetForegroundWindow()
        if ($fg -ne $orig -and $fg -ne [IntPtr]::Zero) {
            $procId = [uint32]0
            [void][W.U]::GetWindowThreadProcessId($fg, [ref]$procId)
            if ($pids.ContainsKey($procId)) { [void][W.U]::ShowWindow($fg, 7); break }  # 7 = minimizar sem ativar
        }
    }
}
if ($orig) { [void][W.U]::SetForegroundWindow($orig) }

