"""Write the settings table of the Skill and config.sample.json from the setting registry (site/build.py writes the
README tables).

Run after changing the registry: python site/render_settings.py"""

import sys
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY / "src"))

from pro_katalk.core.setting_documents import GENERATED_PATHS, render_document  # noqa: E402

for relative_path in GENERATED_PATHS:
    file_path = REPOSITORY / relative_path
    file_path.write_text(render_document(relative_path, file_path.read_text(encoding="utf-8")), encoding="utf-8")
    print("written:", relative_path)
