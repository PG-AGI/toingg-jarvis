"""Keep installed resources separate from per-user settings."""
import json
import os
from pathlib import Path
import sys
import tempfile


def config_path(resources, frozen):
    if not frozen:
        return Path(resources) / 'config.json'
    if sys.platform == 'win32':
        base = Path(os.environ['LOCALAPPDATA'])
    elif sys.platform == 'darwin':
        base = Path.home() / 'Library' / 'Application Support'
    else:
        base = Path(os.environ.get('XDG_CONFIG_HOME') or '.')
        if not base.is_absolute():
            base = Path.home() / '.config'
    folder = base / 'ToinggJarvis'
    # Preserve inherited Windows ACLs, including the app container identity.
    mode = 0o777 if sys.platform == 'win32' else 0o700
    folder.mkdir(mode=mode, parents=True, exist_ok=True)
    return folder / 'config.json'


def verify_package(web, visual, config, frozen):
    root = Path(web).parent
    if frozen and (root / 'config.json').exists():
        raise ValueError('Unexpected private config in bundle')
    for page in (web, visual):
        if '<html' not in Path(page).read_text(encoding='utf-8').lower():
            raise ValueError(f'Invalid page: {page}')
    sample = json.loads((root / 'config.example.json').read_text(encoding='utf-8'))
    if sample.get('TOKEN') != 'your-token-here' or not sample.get('WS_URL'):
        raise ValueError('Invalid sample config')
    print('OK: both HTML pages and sample config; no API calls')
    if frozen:
        with tempfile.NamedTemporaryFile(mode='w+', encoding='utf-8', dir=config.parent) as probe:
            json.dump(sample, probe)
            probe.seek(0)
            if json.load(probe) != sample:
                raise ValueError('Settings round trip failed')
        print('OK: writable user settings')
