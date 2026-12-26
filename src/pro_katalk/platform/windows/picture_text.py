"""Words of a window that draws them itself: read from its picture with the OCR built into Windows."""

import os
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

# Starting PowerShell and reading one small window takes about a second
READ_TIMEOUT_SECONDS = 20.0
PICTURE_VARIABLE = "PRO_KATALK_PICTURE"
# Windows PowerShell can call the WinRT OCR directly, so nothing has to be installed beyond the display language
SCRIPT = """
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType=WindowsRuntime]
$null = [Windows.Storage.StorageFile, Windows.Foundation, ContentType=WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Wait-Result($operation, $type) {
    $task = $asTask.MakeGenericMethod($type).Invoke($null, @($operation)); $null = $task.Wait(-1); $task.Result
}
$file = Wait-Result ([Windows.Storage.StorageFile]::GetFileFromPathAsync($env:PRO_KATALK_PICTURE)) ([Windows.Storage.StorageFile])
$stream = Wait-Result ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Wait-Result ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Wait-Result ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
(Wait-Result ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])).Text
$stream.Dispose()
"""


def read_picture_text(picture: Image.Image) -> str:
    """Raises or returns "" when it cannot be read. The picture is a temporary file, deleted at once."""
    with tempfile.TemporaryDirectory(prefix="pro-katalk-", ignore_cleanup_errors=True) as folder:
        path = Path(folder) / "window.png"
        picture.save(path)
        # The full path, so that no other program named powershell is picked up
        powershell = Path(os.environ["SystemRoot"], "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
        result = subprocess.run(
            [str(powershell), "-NoProfile", "-NonInteractive", "-Command", SCRIPT],
            env={**os.environ, PICTURE_VARIABLE: str(path)},
            capture_output=True,
            timeout=READ_TIMEOUT_SECONDS,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    return result.stdout.decode("utf-8", "replace").strip() if result.returncode == 0 else ""
