"""Words of a window that draws them itself: read from its picture with the OCR built into Windows."""

import base64
import io
import os
import queue
import subprocess
import threading
import time
from pathlib import Path

from PIL import Image

# Starting PowerShell and reading one small window takes about a second
READ_TIMEOUT_SECONDS = 20.0
# Windows PowerShell can call the WinRT OCR directly, so nothing has to be installed beyond the display language.
# Each input line is "number picture" and each output line "number words", base64: the picture never becomes a file.
# A failed recognition answers with no words, never with those of the picture before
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
    $number, $data = $line -split ' ', 2
    $text = ''
    try {
    $memory = New-Object System.IO.MemoryStream(,[Convert]::FromBase64String($data))
    $stream = [System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($memory)
    $type = [Windows.Graphics.Imaging.BitmapDecoder]
    $decoder = Wait-Result ($type::CreateAsync($stream)) ($type)
    $bitmap = Wait-Result ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $text = (Wait-Result ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])).Text
    $memory.Dispose()
    } catch { $text = '' }
    [Console]::Out.WriteLine($number + ' ' + [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes([string]$text)))
}
"""


class PictureReader:
    """One OCR process for as long as the reader lives, replaced when it stops answering"""

    def __init__(self):
        self.number = 0
        self._start()

    def _start(self) -> None:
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
        threading.Thread(target=self._collect, args=(self.process, self.answers), daemon=True).start()

    @staticmethod
    def _collect(process: subprocess.Popen, answers: queue.Queue) -> None:
        for line in process.stdout:
            answers.put(line)
        answers.put(None)  # the process ended

    def read(self, picture: Image.Image) -> str | None:
        """None when the process gave no answer (it is replaced). Only the answer with this picture's number is taken"""
        buffer = io.BytesIO()
        picture.save(buffer, "PNG")
        self.number += 1
        number = str(self.number).encode()
        deadline = time.monotonic() + READ_TIMEOUT_SECONDS
        try:
            self.process.stdin.write(number + b" " + base64.b64encode(buffer.getvalue()) + b"\n")
            self.process.stdin.flush()
            while True:
                answer = self.answers.get(timeout=max(0.0, deadline - time.monotonic()))
                if answer is None:
                    break
                answered, _, words = answer.strip().partition(b" ")
                if answered == number:
                    return base64.b64decode(words).decode("utf-8", "replace").strip()
        except (queue.Empty, OSError):
            pass
        self.close()
        self._start()
        return None

    def close(self) -> None:
        self.process.kill()


def read_picture_text(picture: Image.Image) -> str:
    """One picture; "" when it cannot be read"""
    reader = PictureReader()
    try:
        return reader.read(picture) or ""
    finally:
        reader.close()
