# Rebuild the VVX 250 wallpaper. Keep the top, bottom and left clear for Poly labels.
Add-Type -AssemblyName System.Drawing
$bmp = [Drawing.Bitmap]::new(320,240,[Drawing.Imaging.PixelFormat]::Format24bppRgb)
$g = [Drawing.Graphics]::FromImage($bmp)
$g.SmoothingMode = 'AntiAlias'
$g.TextRenderingHint = 'AntiAliasGridFit'
$rect = [Drawing.Rectangle]::new(0,0,320,240)
$gradient = [Drawing.Drawing2D.LinearGradientBrush]::new($rect,[Drawing.Color]::FromArgb(7,17,34),[Drawing.Color]::FromArgb(11,48,65),35)
$g.FillRectangle($gradient,$rect)
for ($row=0; $row -lt 18; $row++) {
    $pen = [Drawing.Pen]::new([Drawing.Color]::FromArgb((85-3*$row),44,191,207),1)
    $g.DrawBezier($pen,0,(167+$row*3),100,(88+$row*6),180,(300-$row*2),320,(169+$row*2))
    $pen.Dispose()
}
$mint = [Drawing.SolidBrush]::new([Drawing.Color]::FromArgb(105,245,216))
$font = [Drawing.Font]::new("Segoe UI",21,[Drawing.FontStyle]::Bold,[Drawing.GraphicsUnit]::Pixel)
$small = [Drawing.Font]::new("Segoe UI",13,[Drawing.FontStyle]::Bold,[Drawing.GraphicsUnit]::Pixel)
$heights = 8,20,34,17,28,10,16
$wave = [Drawing.Pen]::new($mint,4)
$wave.StartCap = $wave.EndCap = 'Round'
for ($i=0; $i -lt $heights.Length; $i++) {
    $x=211+8*$i
    $g.DrawLine($wave,$x,(88-$heights[$i]/2),$x,(88+$heights[$i]/2))
}
$center = [Drawing.StringFormat]::new()
$center.Alignment='Center'
$g.DrawString("Deskline",$font,[Drawing.Brushes]::White,235,112,$center)
$g.DrawString("DIAL  101",$small,$mint,235,144,$center)
$bmp.Save((Join-Path $PSScriptRoot 'deskline.bmp'),[Drawing.Imaging.ImageFormat]::Bmp)
$bmp.Save((Join-Path $PSScriptRoot 'deskline.jpg'),[Drawing.Imaging.ImageFormat]::Jpeg)
foreach ($resource in @($center,$wave,$small,$font,$mint,$gradient,$g,$bmp)) {$resource.Dispose()}
