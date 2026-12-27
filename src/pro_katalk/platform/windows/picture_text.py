"""Words of a window that draws them itself: read from its picture with the OCR built into Windows."""

import base64
import io
import os
import queue
import subprocess
import threading
from pathlib import Path

from PIL import Image

# Starting PowerShell and reading one small window takes about a second
READ_TIMEOUT_SECONDS = 20.0
# Windows PowerShell can call the WinRT OCR directly, so nothing has to be installed beyond the display language.
# Each input line is one picture and each output line its words, both base64: the picture never becomes a file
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
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
while ($null -ne ($line = [Console]::In.ReadLine())) {
    $memory = New-Object System.IO.MemoryStream(,[Convert]::FromBase64String($line))
    $stream = [System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($memory)
    $type = [Windows.Graphics.Imaging.BitmapDecoder]
    $decoder = Wait-Result ($type::CreateAsync($stream)) ($type)
    $bitmap = Wait-Result ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $text = (Wait-Result ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])).Text
    [Console]::Out.WriteLine([Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($text)))
    $memory.Dispose()
}
"""


class PictureReader:
    """One OCR process for as long as the reader lives"""

    def __init__(self):
        # The full path, so that no other program named powershell is picked up
        powershell = Path(os.environ["SystemRoot"], "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
        encoded = base64.b64encode(SCRIPT.encode("utf-16-le")).decode()
        self.process = subprocess.Popen(
            [str(powershell), "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.answers: queue.Queue[bytes | None] = queue.Queue()
        threading.Thread(target=self._collect, daemon=True).start()

    def _collect(self) -> None:
        for line in self.process.stdout:
            self.answers.put(line)
        self.answers.put(None)  # the process ended

    def read(self, picture: Image.Image) -> str:
        """Raises when no answer comes: silence must not look like a picture without words"""
        buffer = io.BytesIO()
        picture.save(buffer, "PNG")
        self.process.stdin.write(base64.b64encode(buffer.getvalue()) + b"\n")
        self.process.stdin.flush()
        answer = self.answers.get(timeout=READ_TIMEOUT_SECONDS)
        if answer is None:
            raise RuntimeError("the picture reader ended")
        return base64.b64decode(answer.strip()).decode("utf-8", "replace").strip()

    def close(self) -> None:
        self.process.kill()


def read_picture_text(picture: Image.Image) -> str:
    """One picture. Raises when it cannot be read"""
    reader = PictureReader()
    try:
        return reader.read(picture)
    finally:
        reader.close()
