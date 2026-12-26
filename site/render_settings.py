"""Write the settings tables of the README files and the Skill, and config.sample.json, from the setting registry.

Run after changing the registry: python site/render_settings.py"""

import sys
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY / "src"))

from pro_katalk.core.setting_documents import SAMPLE_CONFIG_PATH, TABLE_BY_PATH, render_document  # noqa: E402

for relative_path in (SAMPLE_CONFIG_PATH, *TABLE_BY_PATH):
    file_path = REPOSITORY / relative_path
    file_path.write_text(render_document(relative_path, file_path.read_text(encoding="utf-8")), encoding="utf-8")
    print("written:", relative_path)
