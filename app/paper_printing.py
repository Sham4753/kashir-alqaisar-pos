"""A4 driver transport. Reuses the Arabic structured renderer, not ESC/POS on office printers."""
import base64
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from PIL import Image


def paginate_structured(text, render, width=1440, height=2036):
    """Page at command/row boundaries, retaining complete wrapped rows when they fit."""
    pages = []
    page = Image.new('L', (width, height), 255)
    y = 0
    # One structured row can wrap over several lines. Rendering it as a unit
    # avoids splitting an ordinary long Arabic name across two sheets.
    for line in str(text).splitlines():
        strip = render(line, width)
        if y and y + strip.height > height:
            pages.append(page)
            page = Image.new('L', (width, height), 255)
            y = 0
        for top in range(0, strip.height, height):
            chunk = strip.crop((0, top, width, min(strip.height, top + height)))
            page.paste(chunk, (0, y))
            y += chunk.height
            if y >= height:
                pages.append(page)
                page = Image.new('L', (width, height), 255)
                y = 0
    if y or not pages:
        pages.append(page)
    return pages


def submit_a4_windows_print(printer_name, text, render, document_name='CAESAR A4'):
    if sys.platform != 'win32':
        return {'ok': False, 'status': 'unavailable', 'message': 'طباعة A4 تتطلب تعريف Windows'}
    try:
        with tempfile.TemporaryDirectory(prefix='caesar_a4_') as directory:
            paths = []
            for index, page in enumerate(paginate_structured(text, render)):
                path = Path(directory) / f'page-{index}.png'
                page.save(path)
                paths.append(str(path))
            # Config is data, not executable PowerShell. This also handles Arabic
            # names, quotes and placeholder-like names without substitution bugs.
            config = base64.b64encode(json.dumps({'printer': printer_name, 'document': document_name, 'pages': paths}, ensure_ascii=False).encode('utf-8')).decode('ascii')
            script = "$cfg = ConvertFrom-Json ([System.Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('" + config + "')))\n" + r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$doc = New-Object System.Drawing.Printing.PrintDocument
$doc.PrinterSettings.PrinterName = $cfg.printer
if (-not $doc.PrinterSettings.IsValid) { throw 'Windows printer unavailable' }
$doc.DocumentName = $cfg.document
$doc.PrintController = New-Object System.Drawing.Printing.StandardPrintController
$paper = New-Object System.Drawing.Printing.PaperSize('A4', 827, 1169)
$doc.DefaultPageSettings.PaperSize = $paper
$doc.DefaultPageSettings.Margins = New-Object System.Drawing.Printing.Margins(30,30,30,30)
$script:pages = @($cfg.pages)
$script:pageIndex = 0
$doc.add_PrintPage({
    param($sender, $e)
    $img = [System.Drawing.Image]::FromFile($script:pages[$script:pageIndex])
    try { $e.Graphics.DrawImage($img, $e.MarginBounds) } finally { $img.Dispose() }
    $script:pageIndex++
    $e.HasMorePages = $script:pageIndex -lt $script:pages.Count
})
try { $doc.Print() } finally { $doc.Dispose() }
"""
            # EncodedCommand avoids codepage loss on the Windows command line.
            encoded = base64.b64encode(script.encode('utf-16-le')).decode('ascii')
            result = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-EncodedCommand', encoded],
                                    capture_output=True, timeout=120, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            if result.returncode:
                return {'ok': False, 'status': 'failed', 'message': 'تعذر إرسال A4 إلى تعريف Windows'}
        return {'ok': True, 'status': 'submitted', 'message': 'تم تسليم صفحات A4 إلى طابور Windows', 'document_name': document_name}
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        return {'ok': False, 'status': 'failed', 'message': 'تعذر طباعة A4: ' + str(exc)[:160]}
