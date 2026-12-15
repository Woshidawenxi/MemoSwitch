from pathlib import Path
import importlib.util
ROOT=Path(__file__).resolve().parents[1]
path=ROOT/'skills/conversation-asset-curator/scripts/archive_incremental.py'
if not path.is_file():path=Path(__file__).resolve().parent/'_vendor/archive_incremental.py'
spec=importlib.util.spec_from_file_location('memoswitch_archive',path)
archive=importlib.util.module_from_spec(spec);spec.loader.exec_module(archive)
