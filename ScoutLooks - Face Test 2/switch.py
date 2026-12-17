"""Switch only the active ScoutLooks plug-in between Studio 1.3.3 and Face Test 2."""
from datetime import datetime
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
STUDIO = ROOT / 'Recon Squad Studio' / 'studio'
RELEASE = 'ad943d89ed550a1b0a4661197d25d244e28a17e6a1c0943959538477d701fe98'
TEST = 'bc50189d08b8d0885377ce69d513103e6cdb81c566ae4814b7b396b075a4c16d'


def switch(mode):
    if mode not in ('install', 'restore'):
        raise ValueError('Run Install Face Test.cmd or Restore Studio 1.3.3.cmd.')
    if not (STUDIO / 'studio.py').is_file() or STUDIO.resolve() != STUDIO:
        raise ValueError('Extract the test folder beside AOT3.exe and Recon Squad Studio 1.3.3.')
    sys.path.insert(0, str(STUDIO))
    import studio
    restoring = mode == 'restore'
    if studio.PLUGIN_HASH != RELEASE or studio.PLUGIN != Path('plugins/ScoutLooks.dll'):
        raise ValueError('Use the original Recon Squad Studio 1.3.3 folder for this comparison.')
    if studio.locations.is_running():
        raise ValueError('Close AOT3 first.')
    if not restoring:
        studio.verify_game(ROOT)
    official = studio.read(STUDIO / 'ScoutLooks.dll')
    if not official or studio.sha(official) != RELEASE:
        raise ValueError('Extract a clean copy of Recon Squad Studio 1.3.3.')
    current = studio.read(ROOT / studio.PLUGIN)
    if not current or studio.sha(current) not in (TEST, RELEASE):
        raise ValueError('Expected the plug-in installed by Studio 1.3.3 or Face Test 2. '
                         'Check the installed version before continuing.')
    target = official if restoring else studio.read(HERE / 'ScoutLooks.dll')
    if not target or studio.sha(target) != (RELEASE if restoring else TEST):
        raise ValueError('The test file is missing or damaged. Extract the test ZIP again.')
    name = 'Studio 1.3.3' if restoring else 'Face Test 2'
    if current == target:
        print(name + ' is already active.')
        return
    log = ROOT / 'ScoutLooks.log'
    content = None
    if log.is_file() and log.resolve() == log and log.stat().st_size <= 1024 * 1024:
        content = studio.read(log)
    print('This will back up plugins/ScoutLooks.dll and switch to ' + name + '.')
    if input('Continue? [y/N] ').strip().lower() not in ('y', 'yes'):
        print('Cancelled.')
        return
    if content:
        label = 'test' if restoring else 'release'
        path = HERE / (datetime.now().strftime('%Y%m%d-%H%M%S-%f') + '-' + label + '.log')
        with path.open('xb') as f:
            f.write(content)
        print('Saved the previous game log as ' + path.name)
    backup = studio.write_mod(ROOT, {studio.PLUGIN: (current, target)})
    print(name + ' is active. Backup folder:', backup)


if __name__ == '__main__':
    try:
        switch(sys.argv[1] if len(sys.argv) == 2 else '')
    except (OSError, EOFError, ValueError, ImportError, AttributeError, RuntimeError) as err:
        sys.exit('Could not switch plug-ins. ' + str(err))
