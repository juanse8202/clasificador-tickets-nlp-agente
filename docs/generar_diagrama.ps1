# Diagrama técnico reproducible. Ejecutar desde cualquier carpeta con PowerShell.
Add-Type -AssemblyName System.Drawing
$canvas = New-Object System.Drawing.Bitmap 1800,1420
$g = [System.Drawing.Graphics]::FromImage($canvas)
$g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
$g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::AntiAliasGridFit
$g.Clear([System.Drawing.ColorTranslator]::FromHtml('#FAF9FD'))
$ink = [System.Drawing.ColorTranslator]::FromHtml('#29223D')
$purple = [System.Drawing.ColorTranslator]::FromHtml('#6952C8')
$titleFont = New-Object System.Drawing.Font 'Segoe UI',34,([System.Drawing.FontStyle]::Bold)
$headingFont = New-Object System.Drawing.Font 'Segoe UI',22,([System.Drawing.FontStyle]::Bold)
$bodyFont = New-Object System.Drawing.Font 'Segoe UI',17
$labelFont = New-Object System.Drawing.Font 'Segoe UI',16
$inkBrush = New-Object System.Drawing.SolidBrush $ink
$purpleBrush = New-Object System.Drawing.SolidBrush $purple
$linePen = New-Object System.Drawing.Pen $purple,3
$linePen.CustomEndCap = New-Object System.Drawing.Drawing2D.AdjustableArrowCap 5,6
$format = New-Object System.Drawing.StringFormat
$format.Alignment = [System.Drawing.StringAlignment]::Center
$format.LineAlignment = [System.Drawing.StringAlignment]::Center
function Text($value,$x,$y,$w,$h,$font,$brush) {
    $g.DrawString($value,$font,$brush,[System.Drawing.RectangleF]::new($x,$y,$w,$h),$format)
}
function Box($x,$y,$w,$h,$heading,$body,$fill='#EFEBFC',$stroke='#6952C8') {
    $path = New-Object System.Drawing.Drawing2D.GraphicsPath
    $r=24
    $path.AddArc($x,$y,$r,$r,180,90)
    $path.AddArc(($x+$w-$r),$y,$r,$r,270,90)
    $path.AddArc(($x+$w-$r),($y+$h-$r),$r,$r,0,90)
    $path.AddArc($x,($y+$h-$r),$r,$r,90,90)
    $path.CloseFigure()
    $brush = New-Object System.Drawing.SolidBrush ([System.Drawing.ColorTranslator]::FromHtml($fill))
    $pen = New-Object System.Drawing.Pen ([System.Drawing.ColorTranslator]::FromHtml($stroke)),2
    $g.FillPath($brush,$path); $g.DrawPath($pen,$path)
    Text $heading ($x+12) ($y+8) ($w-24) 42 $headingFont $inkBrush
    Text $body ($x+16) ($y+51) ($w-32) ($h-59) $bodyFont $inkBrush
    $brush.Dispose(); $pen.Dispose(); $path.Dispose()
}
function Arrow($points) {
    $p = [System.Drawing.PointF[]]@($points | ForEach-Object { [System.Drawing.PointF]::new($_[0],$_[1]) })
    $g.DrawLines($linePen,$p)
}
function Label($value,$x,$y,$w,$h=32) {
    $background = New-Object System.Drawing.SolidBrush ([System.Drawing.ColorTranslator]::FromHtml('#FAF9FD'))
    $g.FillRectangle($background,$x,$y,$w,$h)
    Text $value $x $y $w $h $labelFont $purpleBrush
    $background.Dispose()
}

Text 'RECORRIDO DE UNA SOLICITUD' 40 18 1720 60 $titleFont $inkBrush
Text 'Agente de recepción · modelo activo v5 · seis áreas de atención' 40 80 1720 38 $bodyFont $purpleBrush
Box 660 140 480 95 '1. Mensaje del cliente' '/asistente → POST /agent/chat' '#EAF2FD' '#427BB9'
Arrow @(@(900,235),@(900,275))
Box 620 275 560 110 '2. Evaluar el contexto' 'LLM + reglas de la aplicación`nHistorial, alcance, riesgo y prioridad'.Replace('`n',"`n")

Arrow @(@(620,305),@(305,305),@(305,440))
Label 'Faltan datos o hay varios problemas' 60 347 495 65
Box 70 440 470 125 'Pedir aclaración o prioridad' 'Conservar el contexto y evaluar`nla respuesta del cliente'.Replace('`n',"`n") '#EAF2FD' '#427BB9'
Arrow @(@(70,500),@(30,500),@(30,185),@(660,185))

Arrow @(@(1180,305),@(1530,305),@(1530,440))
Label 'Petición humana, riesgo o fallo' 1280 350 475 60
Box 1320 440 420 125 'Derivar a una persona' 'También si el cliente no puede`npriorizar tras la pregunta'.Replace('`n',"`n")

Arrow @(@(620,365),@(580,365),@(580,690),@(490,690))
Box 70 640 420 100 'Fuera de alcance' 'Informar el límite; cerrar sin ticket' '#FFF0E9' '#C57049'
Label 'Consulta ajena al servicio' 55 590 450

Arrow @(@(900,385),@(900,440))
Box 620 440 560 140 '3. Clasificar con el pipeline' 'TF-IDF de palabras y caracteres`nRegresión Logística v5`nDevuelve área y probabilidades'.Replace('`n',"`n") '#E5F4EC' '#328267'
Arrow @(@(900,580),@(900,640))
Box 620 640 560 145 '4. Comprobar incertidumbre' 'Sin vocabulario: pedir detalles`nMargen entre las dos primeras < 0,10:`ncomo máximo dos aclaraciones numéricas'.Replace('`n',"`n") '#E5F4EC' '#328267'
Arrow @(@(620,680),@(550,680),@(550,500),@(540,500))
Arrow @(@(1180,700),@(1260,700),@(1260,900),@(1320,900))
Label 'Ambigüedad persistente' 1220 735 540

Arrow @(@(900,785),@(900,830))
Label 'Margen suficiente' 640 791 520
Box 620 830 560 125 '5. Revisar coherencia del área' 'El LLM contrasta la sugerencia con`nla solicitud; no sustituye la etiqueta'.Replace('`n',"`n") '#E5F4EC' '#328267'
Arrow @(@(1180,860),@(1320,860))
Label 'Desacuerdo' 1180 816 140
Arrow @(@(1530,565),@(1530,830))
Box 1320 830 420 150 'Revisión humana' '/admin/revisiones-agente`nAprobar, corregir o rechazar'.Replace('`n',"`n")

Arrow @(@(900,955),@(900,1040))
Label 'Área coherente y disponible' 620 975 560
Box 600 1040 600 140 '6. Crear ticket automáticamente' 'Guardar en SQLite y notificar al área`nMostrar código al cliente`nSin aprobación humana previa'.Replace('`n',"`n") '#DDF3E5' '#328267'
Arrow @(@(1530,980),@(1530,1040))
Box 1320 1040 420 140 'Resolver revisión' 'Aprobar/corregir: ticket y aviso`nRechazar: cerrar sin ticket`nFallo de registro: seguir en revisión'.Replace('`n',"`n")

Box 70 1240 1670 125 'Aprendizaje posterior: proceso separado de la conversación' 'Correcciones humanas auditadas → reentrenar y validar un candidato → seleccionar versión → reiniciar la API.`nCorregir un ticket no cambia el modelo en ejecución. Las probabilidades y el margen no garantizan exactitud.'.Replace('`n',"`n") '#F0EFF5' '#A19AAD'
$destination = Join-Path $PSScriptRoot 'diagrama_recorrido_agente.png'
$canvas.Save($destination,[System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $canvas.Dispose()
Write-Output $destination
