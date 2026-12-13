"""Portable editor backend. The two game save chunks are read-only."""
from pathlib import Path
from datetime import datetime
import hashlib
import os
import tempfile

import cap99
import decode_aot3_save
import locations
import profiles
import roster
import snapshot

BUILD = "7025ed923ee5561d4102f3bcb33739039347076d05e8f7625da41d4d374fee13"
PLUGIN = Path('plugins/ScoutLooks.dll')
CONFIG = Path('aot3mods/ScoutLooks/scouts.bin')
CAP = Path('asset/archive/z_ReconSquad99.arc')
BINARY = Path(__file__).with_name('ScoutLooks.dll')
CAP_HASH = '4d81323b06045e5d32b92dea4610e512916a5969ae888fa025d14d1d69365a84'
PLUGIN_HASH = 'e0d822a70b41ff41d6d7309361ccb5bff04b2ee122c86fe06346a421fc67f7a1'
# Only upgrade recognized ScoutLooks releases.
PREVIOUS_PLUGIN_HASHES = {
    'c2d004c1249273042fd0b3ec8c2a949f468c8e7b8c8b27073388eacdb15cd8e8',  # 0.3, 0.3.1
    '3d9ad531f3ac437bb1de1dbdb1908d43ae86e35a415a4b2c7cbba6add0e56be2',  # 0.3.2
    '56edd04a7788358172f0511c0ce58dbf96867ff3348ab2e114f3d843fad1b301',  # 0.3.3
    '42cd9dca34a7c216d47b533ddea2da8b3ab633af2c3309a7fb8b48fd1b818e13',  # 0.3.4
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    if path.is_symlink():
        raise ValueError(f'Unexpected file link at {path}')
    return path.read_bytes() if path.exists() else None


def _plugin_status(current):
    if current is None:
        return 'missing'
    digest = sha(current)
    if digest == PLUGIN_HASH:
        return 'current'
    return 'outdated' if digest in PREVIOUS_PLUGIN_HASHES else 'unknown'


def plugin_status(game):
    """Classify the installed plug-in by its contents without loading it."""
    return _plugin_status(read(Path(game) / PLUGIN))


def verify_game(game):
    if sha((game / 'AOT3.exe').read_bytes()) != BUILD:
        raise ValueError('This Steam game build has not been tested. No files were changed.')
    decode_aot3_save.configure_game(game)


def missing_loader_parts(game):
    """Check the selected game's root, independently of the Python launcher."""
    missing = []
    if not (game / 'dinput8.dll').is_file():
        missing.append('dinput8.dll')
    if not (game / 'plugins').is_dir():
        missing.append('the plugins folder')
    return missing


def loader_problem(game):
    missing = missing_loader_parts(game)
    if not missing:
        return None
    hint = ''
    # Look only one level down for an accidentally nested loader extraction.
    # Never move a DLL or replace an existing mod on the player's behalf.
    try:
        for folder in game.iterdir():
            if (folder.is_dir() and not folder.is_symlink() and
                    (folder / 'dinput8.dll').is_file() and
                    (folder / 'plugins/aot3_hook.dll').is_file()):
                hint = f'Loader files found one folder too deep in "{folder.name}".\n\n'
                break
    except OSError:
        pass
    return ('Custom looks require AOT3 Mod Loader.\n\n'
            f'Studio could not find {" and ".join(missing)} beside AOT3.exe in\n{game}\n\n'
            f'{hint}Check the Game folder in Studio. With AOT3 closed, extract the contents '
            'of the separate Mod Loader ZIP directly beside AOT3.exe. See START HERE.txt '
            'if another mod already uses dinput8.dll.\n\n'
            'If you installed it in this folder, click Apply mod again. Your edits are still staged.')


def slot_summary(data):
    return f'{"Female" if data[0x8f0] else "Male"}   •   Hair {data[0x8f9]}   •   {sum(p != 255 for p in data[0x911:0x915])} accessories'


def _swap(path, expected, new):
    if read(path) != expected:
        raise ValueError(f'{path.name} changed. Reload the roster and try again.')
    if new is None:
        path.unlink()
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as t:
            temp = Path(t.name)
            t.write(new)
        if temp.read_bytes() != new or read(path) != expected:
            raise OSError('File verification failed')
        os.replace(temp, path)
    finally:
        if temp and temp.exists():
            temp.unlink()


def write_mod(game, changes):
    """Changes map relative paths to (expected prior bytes, new bytes)."""
    if not changes:
        return None
    if locations.is_running():
        raise ValueError('Fully close AOT3 before applying. Your staged changes are still here.')
    game = Path(game).resolve()
    for part, (old, new) in changes.items():
        dest = game / part
        if part not in (PLUGIN, CONFIG, CAP) or dest.resolve() != dest or read(dest) != old:
            raise ValueError(f'Unexpected destination or changed file at {part}')
    backup = game / 'aot3mods/ScoutLooks/backups' / datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    if backup.resolve() != backup:
        raise ValueError('Unexpected backup folder link')
    if any(old is not None for old, new in changes.values()):
        backup.mkdir(parents=True, exist_ok=False)
        for part, (old, new) in changes.items():
            if old is not None:
                # The .bak extension keeps backup DLLs and archives inactive.
                target = backup / (part.name + '.bak')
                target.write_bytes(old)
                if read(target) != old:
                    raise OSError('Could not verify the backup')
    else:
        backup = None
    written = []
    try:
        for part, (old, new) in changes.items():
            _swap(game / part, old, new)
            written.append(part)
            if read(game / part) != new:
                raise OSError(f'Could not verify {part}')
    except Exception:
        for part in reversed(written):
            old, new = changes[part]
            _swap(game / part, new, old)
        raise
    return backup


class Project:
    def __init__(self, game, save):
        self.game = Path(game).resolve()
        self.save = Path(save).resolve()
        verify_game(self.game)
        self.stamp = self.save_stamp()
        self.people = roster.list_recruits(self.save, self.game)
        self.by_id = {p['serial']: p for p in self.people}
        self.slots = {n:snapshot.capture(self.save, n) for n in snapshot.list_looks(self.save)}
        if self.stamp != self.save_stamp():
            raise ValueError('The game saved while the roster was loading. Reload and try again.')
        self.before = read(self.game / CONFIG)
        self.looks = profiles.decode(self.before) if self.before is not None else {}
        self.initial = self.looks.copy()
        self.cap = read(self.game / CAP)
        self.loader_cap = cap99.has_loader_cap(self.game)
        self.undo = []

    def save_stamp(self):
        return tuple(sha((self.save / f'{i:08d}.bin').read_bytes()) for i in [3,9])

    def assigned(self, scout):
        value = self.looks.get(profiles.key(scout))
        return value if value and value[0] == scout['visual'] else None

    def unmatched(self):
        return set(self.looks) - {profiles.key(r) for r in self.people if self.assigned(r)}

    def remember(self, updated):
        if updated != self.looks:
            profiles.encode(updated)
            self.undo.append(self.looks)
            self.looks = updated

    def assign(self, serials, slot):
        if slot not in self.slots:
            raise ValueError('Choose a populated saved look.')
        updated = self.looks.copy()
        for serial in serials:
            r = self.by_id[serial]
            key = profiles.key(r)
            if any(k[0] == serial and k != key for k in updated):
                raise ValueError('A different recruit used this serial. Review unmatched copies first.')
            updated[key] = (r['visual'], slot, self.slots[slot])
        self.remember(updated)

    def remove(self, serials):
        updated = self.looks.copy()
        for serial in serials:
            updated.pop(profiles.key(self.by_id[serial]), None)
        self.remember(updated)

    def remove_unmatched(self):
        stale = self.unmatched()
        self.remember({k:v for k,v in self.looks.items() if k not in stale})

    def restore(self, source):
        data = profiles.decode(Path(source).read_bytes())
        self.remember(data)

    def plan(self, install_cap):
        verify_game(self.game)
        if self.save_stamp() != self.stamp:
            raise ValueError('The selected save changed. Reload it before applying.')
        changes = {}
        # A cap-only install remains independent of the loader. Applying an
        # update alone also works if all custom looks were previously cleared.
        if self.looks or not install_cap:
            current = read(self.game / PLUGIN)
            status = _plugin_status(current)
            if self.looks or status == 'outdated':
                problem = loader_problem(self.game)
                if problem:
                    raise ValueError(problem)
                if (self.game / 'plugins/AnzuPreset.dll').exists():
                    raise ValueError('The older single-scout appearance plug-in is active. Move AnzuPreset.dll outside plugins first.')
                dll = BINARY.read_bytes()
                if sha(dll) != PLUGIN_HASH:
                    raise ValueError('The ScoutLooks plug-in differs from the release. Extract a fresh copy.')
                if status == 'unknown':
                    raise ValueError('A different ScoutLooks.dll is already installed. No changes were made.')
                if current != dll:
                    changes[PLUGIN] = (current, dll)
        if self.looks or self.before is not None or PLUGIN in changes:
            if read(self.game / CONFIG) != self.before:
                raise ValueError('Another session changed the assignments. Reload first.')
        if self.looks or self.before is not None:
            encoded = profiles.encode(self.looks)
            if encoded != self.before:
                changes[CONFIG] = (self.before, encoded)
        if install_cap:
            if self.loader_cap or cap99.has_loader_cap(self.game):
                raise ValueError('A file mod already targets the recruitment table. Keep one cap mod only.')
            if self.cap is not None and sha(self.cap) != CAP_HASH:
                raise ValueError('A different recruitment archive is present. It will be left alone.')
            if self.cap is None:
                archive = cap99.build(self.game)
                if sha(archive) != CAP_HASH:
                    raise ValueError('Unexpected recruitment archive')
                changes[CAP] = (None, archive)
        return changes

    def install(self, changes):
        if changes and changes != self.plan(CAP in changes):
            raise ValueError('The installation or assignments changed. Review the mod again.')
        result = write_mod(self.game, changes)
        if CONFIG in changes:
            self.before = changes[CONFIG][1]
            self.initial = self.looks.copy()
            self.undo.clear()
        if CAP in changes:
            self.cap = changes[CAP][1]
        return result

