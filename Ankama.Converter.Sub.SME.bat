<# :
@echo off
chcp 65001 >nul
setlocal
echo ==========================================
echo Traitement des sous-titres en cours...
echo ==========================================

:: Verification : s'il n'y a aucun fichier glisse sur le script
if "%~1"=="" (
    echo Erreur : Aucun fichier detecte.
    echo Veuillez glisser-deposer un ou plusieurs fichiers .srt sur l'icone de ce script.
    pause
    goto :eof
)

:: SAUVEGARDE VITALE : On stocke le chemin du script avant que la boucle ne le decale
set "SCRIPT_PATH=%~f0"

:BoucleFichiers
:: S'il n'y a plus de fichiers a traiter, on sort de la boucle
if "%~1"=="" goto :FinBoucle

:: Definition des variables d'environnement pour PowerShell
set "CURRENT_FILE=%~f1"
set "OUTPUT_FILE=%~dpn1_Fix%~x1"

echo Traitement de : "%~nx1"

:: Appel du script PowerShell integre en utilisant notre variable sauvegardee
powershell -NoProfile -Command "Invoke-Expression (Get-Content -LiteralPath $env:SCRIPT_PATH | Out-String)"

:: On passe au fichier suivant (le /1 est crucial : il decale les fichiers sans ecraser %0)
shift /1
goto :BoucleFichiers

:FinBoucle
echo.
echo ==========================================
echo Termine ! Tous les fichiers ont ete traites.
echo ==========================================
pause
goto :eof
#>

# --- DEBUT DU CODE POWERSHELL ---

# Recuperation des chemins depuis les variables du Batch
$inputFile = $env:CURRENT_FILE
$outputFile = $env:OUTPUT_FILE

# Lecture via .NET pour esquiver totalement les problemes de crochets et versions
$content = [System.IO.File]::ReadAllText($inputFile, [System.Text.Encoding]::UTF8)

# 1. Remplacement des couleurs personnalisees
$content = $content -replace '<c\.fuchsia>', '<font color="#ff00ff">'
$content = $content -replace '<c\.red>', '<font color="#ff0000">'
$content = $content -replace '<c\.yellow>', '<font color="#ffff00">'
$content = $content -replace '<c\.aqua>', '<font color="#00ffff">'
$content = $content -replace '<c\.green>', '<font color="#00ff00">'
$content = $content -replace '<c\.lime>', '<font color="#00ff00">'
$content = $content -replace '</c>', '</font>'

# Separation du texte en blocs de sous-titres
$blocks = $content -split '\r?\n\r?\n'
$newBlocks = @()

foreach ($block in $blocks) {
    if ([string]::IsNullOrWhiteSpace($block)) { continue }
    $lines = $block -split '\r?\n'
    
    if ($lines.Count -ge 3) {
        $time = $lines[1]
        
        # Extraction du texte
        $textLines = @()
        for ($i = 2; $i -lt $lines.Count; $i++) {
            $textLines += $lines[$i]
        }
        $fullText = $textLines -join "`r`n"

        # 2. Ajout de la couleur blanche par defaut
        if (-not $fullText.Contains("<font color=")) {
            if ($fullText.StartsWith("<i>") -and $fullText.EndsWith("</i>")) {
                # S'insere apres <i> et avant </i>
                $fullText = "<i><font color=`"#ffffff`">" + $fullText.Substring(3, $fullText.Length - 7) + "</font></i>"
            } elseif ($fullText.StartsWith("<i>")) {
                # S'insere apres <i>
                $fullText = "<i><font color=`"#ffffff`">" + $fullText.Substring(3) + "</font>"
            } else {
                # Enveloppe le texte normal
                $fullText = "<font color=`"#ffffff`">" + $fullText + "</font>"
            }
        }

        # Creation de l'objet compatible
        $obj = New-Object PSObject
        $obj | Add-Member -MemberType NoteProperty -Name Time -Value $time
        $obj | Add-Member -MemberType NoteProperty -Name Text -Value $fullText
        $newBlocks += $obj
    }
}

# 3. Fusion des sous-titres qui se chevauchent (timecodes identiques)
$mergedBlocks = @()
foreach ($b in $newBlocks) {
    if ($mergedBlocks.Count -gt 0 -and $mergedBlocks[-1].Time -eq $b.Time) {
        $mergedBlocks[-1].Text += "`r`n" + $b.Text
    } else {
        $mergedBlocks += $b
    }
}

# 4. Reconstruction du fichier SRT final avec de nouveaux index propres
$finalOutput = New-Object System.Text.StringBuilder
$counter = 1
foreach ($b in $mergedBlocks) {
    [void]$finalOutput.AppendLine($counter.ToString())
    [void]$finalOutput.AppendLine($b.Time)
    [void]$finalOutput.AppendLine($b.Text)
    [void]$finalOutput.AppendLine()
    $counter++
}

# Sauvegarde finale avec gestion blindee des chemins
[System.IO.File]::WriteAllText($outputFile, $finalOutput.ToString().TrimEnd(), [System.Text.Encoding]::UTF8)