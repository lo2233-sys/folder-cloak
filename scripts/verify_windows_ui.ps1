# Exercise the installed application on the disposable Windows build desktop.
param(
    [Parameter(Mandatory=$true)][int] $AppProcess,
    [Parameter(Mandatory=$true)][string] $Document
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes

$process = Get-Process -Id $AppProcess
$end = [DateTime]::UtcNow.AddSeconds(45)
while ($process.MainWindowHandle -eq [IntPtr]::Zero -and [DateTime]::UtcNow -lt $end) {
    if ($process.HasExited) { throw 'Desktop exited before showing a window.' }
    Start-Sleep -Milliseconds 250
    $process.Refresh()
}
if ($process.MainWindowHandle -eq [IntPtr]::Zero) { throw 'No application window.' }
$window = [System.Windows.Automation.AutomationElement]::FromHandle($process.MainWindowHandle)
Write-Output "Desktop window: $($window.Current.Name)"

function Get-AppControls {
    $window.FindAll(
        [System.Windows.Automation.TreeScope]::Descendants,
        [System.Windows.Automation.Condition]::TrueCondition
    )
}

function Wait-AppControl {
    param([string[]] $Names, [string] $Kind = '', [int] $Timeout = 35)
    $deadline = [DateTime]::UtcNow.AddSeconds($Timeout)
    while ([DateTime]::UtcNow -lt $deadline) {
        foreach ($item in (Get-AppControls)) {
            try {
                # WebView2 can return a null name while replacing the current screen.
                $current = $item.Current
                if ([string]::IsNullOrWhiteSpace($current.Name)) { continue }
                if ($current.Name -notin $Names -or -not $current.IsEnabled) { continue }
                if ($Kind -and $current.ControlType.ProgrammaticName -ne "ControlType.$Kind") { continue }
                return $item
            } catch [System.Windows.Automation.ElementNotAvailableException] {
                continue
            }
        }
        if ($process.HasExited) { throw 'Desktop exited unexpectedly.' }
        Start-Sleep -Milliseconds 300
    }
    throw "Timed out waiting for $Kind $($Names -join ' / ')"
}

function Invoke-AppControl {
    param([System.Windows.Automation.AutomationElement] $Element)
    $pattern = $null
    if ($Element.TryGetCurrentPattern([System.Windows.Automation.ExpandCollapsePattern]::Pattern, [ref]$pattern)) {
        $pattern.Expand()
    } elseif ($Element.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern, [ref]$pattern)) {
        $pattern.Invoke()
    } else {
        throw "No action pattern for $($Element.Current.Name)"
    }
}

function Set-AppText {
    param([System.Windows.Automation.AutomationElement] $Element, [string] $Text)
    $pattern = $Element.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern)
    $pattern.SetValue($Text)
}

try {
    Invoke-AppControl (Wait-AppControl -Names @('Enter a path', '输入路径'))
    Set-AppText (Wait-AppControl -Names @('File or folder', '原文件或文件夹') -Kind 'Edit') $Document
    Invoke-AppControl (Wait-AppControl -Names @('Scan and review', '扫描并核对') -Kind 'Button')
    Write-Output 'Submitted a local PDF in the desktop UI.'
    $editor = Wait-AppControl -Names @('Replacement for 周小雨', '周小雨 替换为') -Kind 'Edit' -Timeout 90
    Set-AppText $editor '联系人甲'
    $image = Wait-AppControl -Names @('Original PDF page', 'PDF 原页') -Timeout 60
    Write-Output "Preview visible: $($image.Current.Name)"
    $check = Wait-AppControl -Names @('郑文博') -Kind 'CheckBox'
    $toggle = $check.GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern)
    if ($toggle.Current.ToggleState -ne [System.Windows.Automation.ToggleState]::On) {
        throw 'Expected a recognized and selected name.'
    }
    $toggle.Toggle()
    Invoke-AppControl (Wait-AppControl -Names @('Create redacted copy','生成脱敏副本') -Kind 'Button')
    $null = Wait-AppControl -Names @('Open Output Folder','打开输出目录') -Kind 'Button' -Timeout 90
    Write-Output 'Installed UI: scan, PDF preview, edited replacement and export passed'
} catch {
    # This test uses only the generated six-file fixture. Scope output to that window.
    foreach ($child in (Get-AppControls | Select-Object -First 90)) {
        try {
            $patterns = $child.GetSupportedPatterns() | ForEach-Object { $_.ProgrammaticName }
            Write-Output "$($child.Current.ControlType.ProgrammaticName) $($child.Current.Name) $patterns"
        } catch [System.Windows.Automation.ElementNotAvailableException] { continue }
    }
    throw
}
