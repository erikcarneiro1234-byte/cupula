# Registra o "Roteador de links" como navegador do Windows (só no seu usuário).
# Depois: Configurações > Aplicativos > Aplicativos padrão > "Roteador de links" > Definir padrão.
# Para desfazer: rode com -Desinstalar e escolha o Chrome de novo como padrão.
param([switch]$Desinstalar)
$nome = "RoteadorLinks"
$py = "C:\Users\PC\AppData\Local\Programs\Python\Python313\pythonw.exe"
$script = Join-Path $PSScriptRoot "roteador.py"
$base = "HKCU:\Software\Clients\StartMenuInternet\$nome"
if ($Desinstalar) {
    Remove-Item "HKCU:\Software\Classes\$nome.URL" -Recurse -Force -ErrorAction SilentlyContinue
    Remove-Item $base -Recurse -Force -ErrorAction SilentlyContinue
    Remove-ItemProperty "HKCU:\Software\RegisteredApplications" -Name $nome -ErrorAction SilentlyContinue
    "Desinstalado. Escolha o Chrome como navegador padrao de novo."
    return
}
$cmd = "`"$py`" `"$script`" `"%1`""
New-Item "HKCU:\Software\Classes\$nome.URL\shell\open\command" -Force | Out-Null
Set-ItemProperty "HKCU:\Software\Classes\$nome.URL" -Name "(default)" -Value "Link (Roteador)"
Set-ItemProperty "HKCU:\Software\Classes\$nome.URL" -Name "URL Protocol" -Value ""
Set-ItemProperty "HKCU:\Software\Classes\$nome.URL\shell\open\command" -Name "(default)" -Value $cmd
New-Item "$base\Capabilities\URLAssociations" -Force | Out-Null
New-Item "$base\shell\open\command" -Force | Out-Null
Set-ItemProperty $base -Name "(default)" -Value "Roteador de links"
Set-ItemProperty "$base\Capabilities" -Name "ApplicationName" -Value "Roteador de links"
Set-ItemProperty "$base\Capabilities" -Name "ApplicationDescription" -Value "Stake no Mimic, o resto no Chrome"
Set-ItemProperty "$base\Capabilities\URLAssociations" -Name "http" -Value "$nome.URL"
Set-ItemProperty "$base\Capabilities\URLAssociations" -Name "https" -Value "$nome.URL"
Set-ItemProperty "$base\shell\open\command" -Name "(default)" -Value "`"$py`" `"$script`""
New-Item "HKCU:\Software\RegisteredApplications" -Force -ErrorAction SilentlyContinue | Out-Null
Set-ItemProperty "HKCU:\Software\RegisteredApplications" -Name $nome -Value "Software\Clients\StartMenuInternet\$nome\Capabilities"
"Instalado. Agora escolha 'Roteador de links' como navegador padrao (abrindo as configuracoes)..."
Start-Process "ms-settings:defaultapps"
