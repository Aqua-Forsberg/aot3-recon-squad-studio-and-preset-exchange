"""Manage staged roster edits, validate compatible mod files and apply changes."""
from pathlib import Path
from datetime import datetime
import hashlib
import os
import tempfile

import aliases
import cap99
import decode_aot3_save
import locations
import mirror
import portrait_layout
import portrait_pack
import portraits
import profiles
import roster
import snapshot

BUILD = "3882b93ad5047dcb2bf3f2c74914d35eb77ab0e505ce7372e7f38d2c9e2c6bd3"
PLUGIN = Path('plugins/ScoutLooks.dll')
CONFIG = Path('aot3mods/ScoutLooks/scouts.bin')
NAMES = CONFIG.with_name('names.bin')
MIRRORS = CONFIG.with_name('mirrors.bin')
CAPES = CONFIG.with_name('capes.bin')
ROUTES = CONFIG.with_name('portraits.bin')
PORTRAIT_PATHS = (ROUTES, *portrait_pack.PATHS, portrait_layout.MANIFEST)
CAP = cap99.ARC_PATH
BINARY = Path(__file__).with_name('ScoutLooks.dll')
CAP_HASH = cap99.SHA256
PLUGIN_HASH = '84f43b8f59c39c3aacfd40139ac27ab985335c2edbcc5de994ae524e470e45fc'
# Only upgrade recognized ScoutLooks releases.
PREVIOUS_PLUGIN_HASHES = {
    '85da011a34f0cb68ab465dffd42b201c54382dfb4f2c7d99481228858926a0af',  # Studio 1.3.4
    'bc50189d08b8d0885377ce69d513103e6cdb81c566ae4814b7b396b075a4c16d',  # Face Test 2
    '9d1c8d2bb3f22c969933034cf57cffc86b0d86d74e22e7b5f8a0e46e1e507e90',  # Studio 1.3.4 compatibility test
    'ad943d89ed550a1b0a4661197d25d244e28a17e6a1c0943959538477d701fe98',  # Studio 1.3.3
    '4d025020e8f020822fab93d44e53d8d7c212cd2619f2c71690e4add0de23da64',  # ScoutLooks 1.3.1
    'a164666fb1e86ee536a22f2b5d48a48a9c32a72c44a210fa9a1161e789987904',  # ScoutLooks 1.3.2 skin test 1
    '5b6216d02fdac359670f2e8fae1b50a06fbb53dc67135964efdd35a341037187',  # 1.1 through 1.3
    'e0d822a70b41ff41d6d7309361ccb5bff04b2ee122c86fe06346a421fc67f7a1',  # 0.3.5 / 1.0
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
    try:
        for folder in game.iterdir():
            if (folder.is_dir() and not folder.is_symlink() and
                    (folder / 'dinput8.dll').is_file() and
                    (folder / 'plugins/aot3_hook.dll').is_file()):
                hint = f'Loader files found one folder too deep in "{folder.name}".\n\n'
                break
    except OSError:
        pass
    return ('Custom looks and names require AOT3 Mod Loader.\n\n'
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
        allowed = part in (PLUGIN, CONFIG, NAMES, MIRRORS, CAPES, CAP, *PORTRAIT_PATHS)
        if (not (allowed or portrait_layout.loose_path(part))
                or dest.resolve() != dest or read(dest) != old):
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
        self.before_names = read(self.game / NAMES)
        self.names = aliases.decode(self.before_names) if self.before_names is not None else {}
        self.initial_names = self.names.copy()
        self.before_mirrors = read(self.game / MIRRORS)
        saved = mirror.decode(self.before_mirrors) if self.before_mirrors is not None else {}
        self.mirrors = mirror.matching(saved, self.looks)
        self.initial_mirrors = self.mirrors.copy()
        self.before_capes = read(self.game / CAPES)
        saved = mirror.decode(self.before_capes, mirror.CAPE_MAGIC) if self.before_capes is not None else {}
        self.capes = mirror.matching(saved, self.looks)
        self.initial_capes = self.capes.copy()
        self.before_portraits = {path:read(self.game / path) for path in PORTRAIT_PATHS}
        if self.before_portraits[portrait_layout.MANIFEST] is not None:
            self.before_portraits.update(portrait_layout.installed(self.game))
        self.framework_portraits = False
        self.initial_auto = self.auto_portraits = self.before_portraits[ROUTES] is not None
        self.skipped = {}
        self.portrait_warnings = {}
        self._icons = {}
        self.cap = read(self.game / CAP)
        self.loader_cap = cap99.has_loader_cap(self.game)
        self.undo = []

    def save_stamp(self):
        return tuple(sha((self.save / f'{i:08d}.bin').read_bytes()) for i in [3,9])

    def assigned(self, scout):
        value = self.looks.get(profiles.key(scout))
        return value if value and value[0] == scout['visual'] else None

    @property
    def dirty(self):
        return (self.looks != self.initial or self.names != self.initial_names
                or self.mirrors != self.initial_mirrors or self.capes != self.initial_capes
                or self.auto_portraits != self.initial_auto)

    def other_side(self, scout):
        return self.mirrors.get(profiles.key(scout)) == scout['visual']

    def show_cape(self, scout):
        return self.capes.get(profiles.key(scout)) == scout['visual']

    def set_other_side(self, serial, enabled):
        self.set_portrait(serial, enabled, self.show_cape(self.by_id[serial]))

    def set_portrait(self, serial, other_side, cape):
        scout = self.by_id[serial]
        if not self.assigned(scout):
            raise ValueError('Assign a saved look before changing the portrait.')
        key = profiles.key(scout)
        def selected(entries, enabled):
            updated = entries.copy()
            if enabled:
                updated[key] = scout['visual']
            else:
                updated.pop(key, None)
            return updated
        self.remember(self.looks, mirrors=selected(self.mirrors, other_side),
                      capes=selected(self.capes, cape))

    def preview(self, scout, *, other_side=None, cape=None):
        """Cache each model view separately for the dialog and game textures."""
        value = self.assigned(scout)
        if not value:
            raise ValueError('Assign a saved look before previewing this scout.')
        look = value[2]
        if other_side is None:
            other_side = self.other_side(scout)
        if cape is None:
            cape = self.show_cape(scout)
        key = (look, other_side, cape)
        if key not in self._icons:
            warnings = []
            try:
                from portrait import generate
                icon = generate(self.game, look, warnings=warnings, other_side=other_side, cape=cape)
            except ImportError as e:
                raise ValueError('Portraits require the full Mod Loader runtime with NumPy and Pillow. '
                                 'Use Open Recon Squad Studio.cmd in the game folder.') from e
            if len(self._icons) >= 2 * profiles.MAX_PROFILES:
                self._icons.pop(next(iter(self._icons)))
            self._icons[key] = (icon, tuple(dict.fromkeys(warnings)))
        return self._icons[key][0]

    def preview_warnings(self, scout, *, other_side=None, cape=None):
        if other_side is None:
            other_side = self.other_side(scout)
        if cape is None:
            cape = self.show_cape(scout)
        value = self.assigned(scout)
        item = self._icons.get((value[2], other_side, cape)) if value else None
        return item[1] if item else ()

    def _plan_portraits(self, changes, progress):
        self.skipped = {}
        self.portrait_warnings = {}
        self.framework_portraits = False
        old = self.before_portraits
        if not (self.auto_portraits or self.initial_auto):
            return
        if any(read(self.game / k) != v for k,v in old.items()):
            raise ValueError('Another session changed the portraits. Reload first.')
        if portrait_layout.installed(self.game) != {p:d for p,d in old.items() if portrait_layout.loose_path(p)}:
            raise ValueError('The loose portrait files in mods/Scout Portraits changed or belong '
                             'to another installation. Check that folder before applying portraits.')
        if any(v is not None for v in old.values()):
            if not (portraits.valid_config(old[ROUTES]) and portrait_layout.valid(self.game, old, ROUTES)):
                raise ValueError('The Scout Portraits files are incomplete or changed. '
                                 'Studio will leave them untouched. Check START HERE.txt.')
        new = {}
        if self.auto_portraits and self.looks:
            self.framework_portraits = portrait_layout.framework(self.game)
            if not self.framework_portraits:
                portrait_pack.check_conflicts(self.game)
            budget = portrait_layout.capacity(self.game) if self.framework_portraits else None
            mapping, config, self.skipped = portraits.plan(self.game, self.save, self.people, self.looks,
                                                          budget=budget)
            if mapping:
                if not portraits.valid_config(config) or len(set(mapping.values())) != len(mapping):
                    raise ValueError('Invalid portrait layout. No changes were made.')
                icons = {}
                for n,(serial, texture) in enumerate(mapping.items(), 1):
                    scout = self.by_id[serial]
                    if progress:
                        progress(f'Portrait {n} of {len(mapping)}  ·  {self.display_name(scout)}')
                    icons[texture] = self.preview(scout)
                    warnings = self.preview_warnings(scout)
                    if warnings:
                        self.portrait_warnings[serial] = warnings
                if progress:
                    progress('Checking the local portrait files…')
                if self.framework_portraits:
                    new = portrait_layout.loose_build(self.game, icons)
                else:
                    new = portrait_pack.build(self.game, icons)
                new[ROUTES] = config
                if self.framework_portraits or portrait_pack.layered(self.game):
                    new[portrait_layout.MANIFEST] = portrait_layout.manifest(new)
        # Publish the pairing after its assets and remove it first.
        assets = sorted((set(old) | set(new)) - {ROUTES})
        for path in ((*assets, ROUTES) if new else (ROUTES, *assets)):
            if old.get(path) != new.get(path):
                changes[path] = (old.get(path), new.get(path))

    def alias(self, scout):
        value = self.names.get(profiles.key(scout))
        return value[1:] if value and value[0] == scout['visual'] else None

    def name_parts(self, scout):
        return self.alias(scout) or scout['name_parts']

    def display_name(self, scout):
        return ' '.join(filter(None, self.name_parts(scout)))

    @staticmethod
    def _check_serial(records, scout):
        identity = profiles.key(scout)
        for key, value in records.items():
            if key[0] == scout['serial'] and (key != identity or value[0] != scout['visual']):
                raise ValueError('A different recruit used this ID. Review unmatched entries first.')

    def rename(self, serial, given, family=''):
        r = self.by_id[serial]
        parts = aliases.clean(given, family)
        if parts == r['name_parts']:
            return self.reset_name(serial)
        self._check_serial(self.names, r)
        updated = self.names.copy()
        updated[profiles.key(r)] = (r['visual'], *parts)
        self.remember(self.looks, updated)

    def reset_name(self, serial):
        r = self.by_id[serial]
        if self.alias(r):
            updated = self.names.copy()
            del updated[profiles.key(r)]
            self.remember(self.looks, updated)

    def _stale(self, records):
        stale = set()
        for key, value in records.items():
            r = self.by_id.get(key[0])
            if not r or profiles.key(r) != key or r['visual'] != value[0]:
                stale.add(key)
        return stale

    def unmatched(self):
        return self._stale(self.looks) | self._stale(self.names)

    def remember(self, updated, names=None, mirrors=None, capes=None):
        if names is None:
            names = self.names
        mirrors = mirror.matching(self.mirrors if mirrors is None else mirrors, updated)
        capes = mirror.matching(self.capes if capes is None else capes, updated)
        if (updated == self.looks and names == self.names and mirrors == self.mirrors
                and capes == self.capes):
            return
        profiles.encode(updated)
        aliases.encode(names)
        mirror.encode(mirrors)
        mirror.encode(capes, mirror.CAPE_MAGIC)
        self.undo.append((self.looks, self.names, self.mirrors, self.capes))
        self.looks, self.names, self.mirrors, self.capes = updated, names, mirrors, capes

    def undo_last(self):
        if self.undo:
            self.looks, self.names, self.mirrors, self.capes = self.undo.pop()

    def assign(self, serials, slot):
        if slot not in self.slots:
            raise ValueError('Choose a populated saved look.')
        updated = self.looks.copy()
        for serial in serials:
            r = self.by_id[serial]
            key = profiles.key(r)
            self._check_serial(updated, r)
            updated[key] = (r['visual'], slot, self.slots[slot])
        self.remember(updated)

    def remove(self, serials):
        updated = self.looks.copy()
        for serial in serials:
            r = self.by_id[serial]
            if self.assigned(r):
                updated.pop(profiles.key(r), None)
        self.remember(updated)

    def remove_unmatched(self):
        stale = self._stale(self.looks)
        stale_names = self._stale(self.names)
        self.remember({k:v for k,v in self.looks.items() if k not in stale},
                      {k:v for k,v in self.names.items() if k not in stale_names})

    def restore(self, source):
        blob = Path(source).read_bytes()
        if blob.startswith(aliases.MAGIC):
            self.remember(self.looks, aliases.decode(blob))
        elif blob.startswith(mirror.CAPE_MAGIC):
            saved = mirror.decode(blob, mirror.CAPE_MAGIC)
            if mirror.matching(saved, self.looks) != saved:
                raise ValueError('Restore the matching scout appearances before restoring cape settings.')
            self.remember(self.looks, capes=saved)
        elif blob.startswith(mirror.MAGIC):
            saved = mirror.decode(blob)
            if mirror.matching(saved, self.looks) != saved:
                raise ValueError('Restore the matching scout appearances before restoring portrait settings.')
            self.remember(self.looks, mirrors=saved)
        else:
            self.remember(profiles.decode(blob))

    def plan(self, install_cap, progress=None):
        verify_game(self.game)
        if self.save_stamp() != self.stamp:
            raise ValueError('The selected save changed. Reload it before applying.')
        changes = {}
        # A cap-only install remains independent of the loader. Applying an
        # update alone also works if all custom looks were previously cleared.
        active = bool(self.looks or self.names)
        if active or self.dirty or not install_cap:
            current = read(self.game / PLUGIN)
            status = _plugin_status(current)
            if active or status == 'outdated':
                problem = loader_problem(self.game)
                if problem:
                    raise ValueError(problem)
                if (self.game / 'plugins/AnzuPreset.dll').exists():
                    raise ValueError('The older single-scout appearance plug-in is active. Move AnzuPreset.dll outside plugins first.')
            if (active or self.dirty) and status == 'unknown':
                raise ValueError('A different ScoutLooks.dll is already installed. No changes were made.')
            if active or status == 'outdated':
                dll = BINARY.read_bytes()
                if sha(dll) != PLUGIN_HASH:
                    raise ValueError('The ScoutLooks plug-in differs from the release. Extract a fresh copy.')
                if current != dll:
                    changes[PLUGIN] = (current, dll)
        if active or self.dirty or PLUGIN in changes:
            if read(self.game / CONFIG) != self.before or read(self.game / NAMES) != self.before_names:
                raise ValueError('Another session changed the assignments. Reload first.')
            if (read(self.game / MIRRORS) != self.before_mirrors
                    or read(self.game / CAPES) != self.before_capes):
                raise ValueError('Another session changed the portrait settings. Reload first.')
        if self.capes != self.initial_capes:
            new = mirror.encode(self.capes, mirror.CAPE_MAGIC) if self.capes else None
            changes[CAPES] = (self.before_capes, new)
        if self.mirrors != self.initial_mirrors:
            new = mirror.encode(self.mirrors) if self.mirrors else None
            changes[MIRRORS] = (self.before_mirrors, new)
        if self.looks or self.before is not None:
            encoded = profiles.encode(self.looks)
            if encoded != self.before:
                changes[CONFIG] = (self.before, encoded)
        if self.names or self.before_names is not None:
            encoded = aliases.encode(self.names)
            if encoded != self.before_names:
                changes[NAMES] = (self.before_names, encoded)
        if install_cap:
            if self.loader_cap or cap99.has_loader_cap(self.game):
                raise ValueError('A file mod already targets the recruitment table. Keep one cap mod only.')
            if self.cap is not None and cap99.installed_bonus(self.game, self.cap) is None:
                raise ValueError('A different recruitment archive is present. It will be left alone.')
            if read(self.game / CAP) != self.cap:
                raise ValueError('The recruitment archive changed. Reload the roster first.')
            archive = cap99.build(self.game)
            if cap99.installed_bonus(self.game, archive) != cap99.source_bonus(self.game):
                raise ValueError('Unexpected recruitment archive')
            if self.cap != archive:
                changes[CAP] = (self.cap, archive)
        self._plan_portraits(changes, progress)
        return changes

    def install(self, changes):
        if changes and changes != self.plan(CAP in changes):
            raise ValueError('The installation or assignments changed. Review the mod again.')
        result = write_mod(self.game, changes)
        for path, (_, data) in changes.items():
            if path in PORTRAIT_PATHS:
                self.before_portraits[path] = data
            elif portrait_layout.loose_path(path):
                if data is None:
                    self.before_portraits.pop(path, None)
                else:
                    self.before_portraits[path] = data
        self.initial_auto = self.auto_portraits = self.before_portraits[ROUTES] is not None
        if CONFIG in changes:
            self.before = changes[CONFIG][1]
            self.initial = self.looks.copy()
        if NAMES in changes:
            self.before_names = changes[NAMES][1]
            self.initial_names = self.names.copy()
        if CAPES in changes:
            self.before_capes = changes[CAPES][1]
            self.initial_capes = self.capes.copy()
        if MIRRORS in changes:
            self.before_mirrors = changes[MIRRORS][1]
            self.initial_mirrors = self.mirrors.copy()
        if CONFIG in changes or NAMES in changes or MIRRORS in changes or CAPES in changes:
            self.undo.clear()
        if CAP in changes:
            self.cap = changes[CAP][1]
        return result
