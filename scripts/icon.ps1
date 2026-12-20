# Native window and tray icon matching the adopted POP mark.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$folder = Join-Path $PSScriptRoot '..\assets'
New-Item -ItemType Directory -Path $folder -Force | Out-Null
$stream = [IO.MemoryStream]::new()
$writer = [IO.BinaryWriter]::new($stream)
$sizes = 16,24,32,48,64,128,256
$writer.Write([int16]0)
$writer.Write([int16]1)
$writer.Write([int16]$sizes.Count)
$payload = [IO.MemoryStream]::new()
foreach ($size in $sizes) {
    $bmp = [Drawing.Bitmap]::new($size,$size)
    $g = [Drawing.Graphics]::FromImage($bmp)
    $g.SmoothingMode = 'AntiAlias'
    $g.ScaleTransform($size/40, $size/40)
    $bg = [Drawing.Drawing2D.GraphicsPath]::new()
    $bg.AddArc(1,1,22,22,180,90)
    $bg.AddArc(17,1,22,22,270,90)
    $bg.AddArc(17,17,22,22,0,90)
    $bg.AddArc(1,17,22,22,90,90)
    $bg.CloseFigure()
    $brush = [Drawing.SolidBrush]::new([Drawing.ColorTranslator]::FromHtml('#286451'))
    $g.FillPath($brush,$bg)
    $pen = [Drawing.Pen]::new([Drawing.Color]::Ivory,4.3)
    $pen.StartCap='Round'
    $pen.EndCap='Round'
    $g.DrawLine($pen,12,29,12,11)
    $g.DrawLine($pen,12,11,22,11)
    $g.DrawArc($pen,16,11,12,12,270,180)
    $g.DrawLine($pen,22,23,18,23)
    $pen.Color = [Drawing.ColorTranslator]::FromHtml('#c4e88a')
    $pen.Width=3.6
    $g.DrawLine($pen,20,28,23,31)
    $g.DrawLine($pen,23,31,30,23)
    $start = $payload.Position
    $image = [IO.MemoryStream]::new()
    $bmp.Save($image,[Drawing.Imaging.ImageFormat]::Png)
    $image.WriteTo($payload)
    $writer.Write([byte]($size%256))
    $writer.Write([byte]($size%256))
    $writer.Write([int16]0)
    $writer.Write([int16]1)
    $writer.Write([int16]32)
    $writer.Write([int]$image.Length)
    $writer.Write([int](6+16*$sizes.Count+$start))
    $image.Dispose()
    $g.Dispose()
    $bmp.Dispose()
    $brush.Dispose()
    $pen.Dispose()
    $bg.Dispose()
}
$payload.WriteTo($stream)
[IO.File]::WriteAllBytes((Join-Path $folder 'pop.ico'),$stream.ToArray())
$writer.Dispose()
$payload.Dispose()
$stream.Dispose()
