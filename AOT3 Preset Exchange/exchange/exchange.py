"""Exchange one AOT3 creator record, never a full save or account identifier."""
from pathlib import Path
import copy
import hashlib
import json
import math
import os
import struct
import tempfile
import time
from datetime import datetime

import decode_aot3_save as codec
import locations
import savecodec
import snapshot

BUILD = '7025ed923ee5561d4102f3bcb33739039347076d05e8f7625da41d4d374fee13'
DEMO_BUILD = 'caecd8e19186abcce9ea18c6a9ca8a22f42339a54349fa802987f7d6214de24a'
FORMAT = 'AOT3-LOOK-1'
CHUNK = '00000003.bin'
STAMP, LABEL, PARAMS = '65690E8D', 'A2EA27D9', '19D9189A'
DATA = {k for group in snapshot._BYTE_GROUPS.values() for k in group}
DATA.update(key for key, count in snapshot._ARRAYS.values())
DATA.update((PARAMS,'6D474B63','FE0FE7FC'))
MAX_FILE = 48 * 1024

# Table 115 describes UI sliders. On this supported build, stock looks
# (tables 135 and 136) and attachment ranges (132) also use these values.
# Extend just the affected bounds. The five optional sliders use zero
# when inactive, with their original positive minimum when enabled.
STORED_EXTREMA = {
    7: (-.85,), 8: (-.5,), 15: (-.7,), 20: (1,), 37: (.4,), 39: (.9,),
    47: (1,), 55: (.3,), 70: (-1,), 76: (.91,), 78: (1,),
    130: (-4, 1), 140: (-4, 1), 150: (-4, 1),
    # These three controls (flag 0x0d) are copied directly. Accept the
    # normalized range as a compatibility bound, not a proven engine limit.
    48: (-1, 1), 49: (-1, 1), 50: (-1, 1),
}
ZERO_ALLOWED = {88, 91, 93, 95, 159}


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def canonical(obj):
    return json.dumps(obj, ensure_ascii=True, sort_keys=True, separators=(',',':'), allow_nan=False).encode('ascii')


def unique(items):
    result = dict(items)
    check(len(result)==len(items), 'The preset has duplicate fields.')
    return result


def timestamp():
    now=time.localtime()
    return dict(tm_sec=now.tm_sec,tm_min=now.tm_min,tm_hour=now.tm_hour,tm_mday=now.tm_mday,
                tm_mon=now.tm_mon-1,tm_year=now.tm_year-1900,tm_wday=(now.tm_wday+1)%7,
                tm_yday=now.tm_yday-1,tm_isdst=int(now.tm_isdst>0))


class Limits(list):
    pass


def read_limits(game):
    with (game/'asset/archive/data0.arc').open('rb') as stream:
        check(struct.unpack('<IIQIIQ',stream.read(32))==(0x9186A482,1,32,32,690,32),'Unknown archive format.')
        stream.seek(32+115*32)
        key,flag,pad,size,offset=struct.unpack('<QIIQQ',stream.read(32))
        check((key,flag,pad,size)==(0xee69c92a0aee1ed4,0xffffffff,0,5320),'Unknown character editor format.')
        stream.seek(offset)
        table=codec.dec_archive(stream.read(size),game)
        stream.seek(32+104*32)
        key,flag,pad,size,offset=struct.unpack('<QIIQQ',stream.read(32))
        check((key,flag,pad,size)==(0x5dc81cb185c23602,0xffffffff,0,640),'Unknown accessory table.')
        stream.seek(offset)
        acc=codec.dec_archive(stream.read(size),game)
        check(digest(acc)=='293fb5d19e8bf018b8a768fb479426b227fe56239b2e4165f292cff73ba8414f',
              'Unsupported accessory table.')
    check(digest(table)=='bdd65477121a57a81c9f129bfd6bf5ff1cb8d72cc26241ae4019e77dd8c69ae0',
          'The creator parameter table differs from the supported version.')
    limits=Limits((table[n+23],struct.unpack_from('<4f',table,n+4)) for n in range(0,len(table),28))
    limits.accessories=[(acc[i+6],acc[i+7]) for i in range(0,26*16,16)]
    return limits


def validate(data, limits):
    check(type(data) is dict and data.keys()==DATA,'Unexpected appearance fields.')
    check(savecodec._valid(dict(data, **{STAMP:timestamp(), LABEL:'0'})),'Invalid creator field type or size.')
    for field in ('6D474B63','FE0FE7FC'):
        check(type(data[field]) is dict and set(data[field])=={'flag0'},'Invalid flags.')
    check(type(data[PARAMS]) is list and len(data[PARAMS])==190, 'Expected 190 parameters.')
    for i,(p,(kind,ranges)) in enumerate(zip(data[PARAMS],limits,strict=True)):
        reason=f'Invalid appearance parameter {i}.'
        check(type(p) is dict and set(p)=={'intValue','floatValue','colorValue'},reason)
        v=p['floatValue']
        check(type(v) in (float,int) and math.isfinite(v) and abs(v)<=100000,reason)
        if kind==1:
            bounds=ranges+STORED_EXTREMA.get(i,())
            low,high=min(bounds),max(bounds)
            if not (low-1e-5<=v<=high+1e-5 or (i in ZERO_ALLOWED and v==0)):
                allowed=f'{low:g} to {high:g}'
                if i in ZERO_ALLOWED:
                    allowed='0 or '+allowed
                raise ValueError(f'Appearance parameter {i} has value {v:.9g}. '
                                 f'This version supports {allowed}.')
        if kind==4:
            check(p['intValue'] in (0,1),reason)
    try:
        native=snapshot._encode(data)
    except (ValueError,TypeError,KeyError,OverflowError,struct.error) as error:
        raise ValueError('This file does not describe a supported appearance.') from error
    check(native is not None and native[0x8f1]<=19, 'This look is empty or has an invalid body setting.')
    for index,limit in list(enumerate((1,19,79,14,29,29,14,9,9,55,18),0x8f0))+[
            (0x908,4),(0x915,29),(0x920,2),(0x921,2),(0x968,99),(0x969,9),(0x96a,1)]:
        check(native[index]<=limit or native[index]==255,'Unrecognized cosmetic setting.')
    for start,upper in ((0x916,24),(0x919,29)):
        check(all(x<=upper or x==255 for x in native[start:start+3]),'Invalid outfit option.')
    hair=native[0x8f9]
    check(hair<=55 and native[0x90c]==(hair+10 if hair<54 else 255 if hair==54 else 200),
          'The hair part does not match the saved hairstyle.')
    for part,(start,end) in zip(native[0x90b:0x911],[(0,9),(10,108),(110,149),(157,160),(151,153),(154,156)]):
        check(start<=part<=end or part==255 or (start==10 and part==200),'Invalid model part.')
    check(native[0x900]==255, 'Unrecognized extra accessory.')
    for j,key in enumerate(native[0x8fc:0x900]):
        part=native[0x911+j]
        if key==255:check(part==255,'Unexpected accessory part.')
        else:check(key<26 and limits.accessories[key]==(part,j),'Unsupported accessory or attachment.')
    return native


def describe(native):
    if native is None:
        return 'Empty'
    return '{}   /   Hair {}   /   Voice {}   /   {} accessories'.format(
        'Female' if native[0x8f0] else 'Male',native[0x8f9],native[0x909],
        sum(p!=255 for p in native[0x911:0x915]))


def unpack(blob, limits):
    check(0<len(blob)<=MAX_FILE,'Invalid preset size.')
    try:
        doc=json.loads(blob.decode('ascii'),object_pairs_hook=unique)
        check(type(doc) is dict and set(doc)=={'format','sha256','look'} and doc['format']==FORMAT,
              'Choose a .aot3look file made by this tool.')
        data=doc['look']
        check(doc['sha256']==digest(canonical(data)), 'This preset is damaged or was edited.')
        native=validate(data,limits)
    except (UnicodeError,json.JSONDecodeError,RecursionError,OverflowError) as error:
        raise ValueError('Unreadable appearance file.') from error
    return data,native


def pack(row,limits):
    check(set(row)==DATA|{STAMP,LABEL},'Unexpected save format.')
    data={key:row[key] for key in DATA}
    original=validate(data,limits)
    blob=canonical(dict(format=FORMAT,sha256=digest(canonical(data)),look=data))+b'\n'
    decoded,native=unpack(blob,limits)
    check(decoded==data and native==original,'The exported preview failed to verify.')
    return blob


def write_once(path,data):
    with path.open('xb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    check(path.read_bytes()==data, 'Could not verify the written file.')


def require_closed():
    check(not locations.is_running(), 'Exit AOT3 completely before changing a preset slot.')


def backups(save):
    local=os.environ.get('LOCALAPPDATA')
    check(local and Path(local).is_absolute(), 'Windows Local AppData folder could not be found.')
    uid=digest(str(save.resolve()).casefold().encode('utf-8'))[:16]
    return Path(local)/'Recon Preset Exchange'/'Backups'/uid


def game_directory(path):
    # Windows "Copy as path" puts quotes around the full executable path.
    p=Path(str(path).strip().strip('"')).resolve()
    if p.name.casefold() in ('aot3.exe','aot3_demo.exe') and p.is_file():
        return p.parent
    return p


def verify_installation(game):
    full=game/'AOT3.exe'
    demo=game/'AOT3_Demo.exe'
    check(not (full.is_file() and demo.is_file()),
          'Choose a Steam installation with only one edition in its folder.')
    is_demo=demo.is_file()
    exe=demo if is_demo else full
    check(exe.is_file(), 'Select AOT3.exe, AOT3_Demo.exe or the folder containing it.')
    check(digest(exe.read_bytes())==(DEMO_BUILD if is_demo else BUILD),
          'Unsupported AOT3 build. No changes were made.')
    return is_demo


class Save:
    def __init__(self,game,folder):
        self.game=game_directory(game)
        self.folder=Path(folder).resolve()
        self.path=self.folder/CHUNK
        check(self.path.resolve()==self.path, 'Select a regular save folder.')
        self.export_only=verify_installation(self.game) or locations.is_demo_save(self.folder)
        codec.configure_game(self.game)
        self.limits=read_limits(self.game)
        self.raw,self.rows=savecodec.read(self.path,self.game)
        self.looks=[snapshot._encode(row) for row in self.rows]
        self.backup_dir=backups(self.folder)

    def require_writable(self):
        check(not self.export_only, 'Demo appearances are export only. Load a full-game save to import or restore.')

    def verify_current(self):
        check(self.path.resolve()==self.path and self.path.read_bytes()==self.raw,
              'The save changed since loading. Reload before continuing.')

    def export(self,slot,dest):
        check(type(slot) is int and 0<=slot<=10 and self.looks[slot] is not None,'Choose a populated look.')
        self.verify_current()
        dest=Path(dest)
        check(dest.suffix.lower()=='.aot3look','Use the .aot3look extension.')
        check(self.folder not in dest.resolve().parents,'Export outside your game save folder.')
        check(not dest.exists(),'That name is already in use. Choose a new file name.')
        blob=pack(self.rows[slot],self.limits)
        write_once(dest,blob)
        return len(blob)

    def preview(self,path):
        with Path(path).open('rb') as f:
            blob=f.read(MAX_FILE+1)
        data,look=unpack(blob,self.limits)
        return blob,describe(look)

    def import_copy(self,slot,blob):
        self.require_writable()
        check(type(slot) is int and 1<=slot<=10, 'Import into a numbered slot from 1 to 10.')
        data,_=unpack(blob,self.limits)
        row=copy.deepcopy(self.rows[slot])
        row.update(data)
        row[STAMP]=timestamp()
        row[LABEL]='0'
        return self._commit(slot,row)

    def restore(self,backup):
        self.require_writable()
        # Restore just the slot touched by that import, keeping subsequent edits.
        backup=Path(backup).resolve()
        check(backup.name==CHUNK and backup.parent.parent==self.backup_dir.resolve(),
              'Choose a backup for the selected save.')
        info=json.loads((backup.parent/'backup.json').read_text(encoding='ascii'),object_pairs_hook=unique)
        check(type(info) is dict and set(info)=={'slot','sha256'},'Invalid backup metadata.')
        slot=info['slot']
        check(type(slot) is int and 1<=slot<=10 and backup.parent.name.endswith(f'-slot-{slot:02d}'),
              'Invalid backup slot.')
        data,old=savecodec.read(backup,self.game)
        check(digest(data)==info['sha256'],'Backup verification failed.')
        if snapshot._encode(old[slot]) is not None:
            pack(old[slot],self.limits)
        return self._commit(slot,old[slot])

    def _commit(self,slot,row):
        self.require_writable()
        require_closed()
        self.verify_current()
        check(type(slot) is int and 1<=slot<=10,'Invalid preset slot.')
        updated=self.rows.copy()
        updated[slot]=row
        expected=snapshot._encode(row)
        new=savecodec.rebuild(self.raw,updated,self.game)
        check(new!=self.raw,'The selected slot already matches.')
        backup=self.backup_dir/(datetime.now().strftime('%Y%m%d-%H%M%S-%f')+f'-slot-{slot:02d}')
        backup.mkdir(parents=True,exist_ok=False)
        write_once(backup/CHUNK,self.raw)
        write_once(backup/'backup.json',canonical(dict(slot=slot,sha256=digest(self.raw))))
        check(savecodec.read(backup/CHUNK,self.game)[1]==self.rows,'Backup verification failed.')
        # Only the selected 00000003.bin is ever replaced.
        def replace(old,content):
            temp=None
            try:
                with tempfile.NamedTemporaryFile(dir=self.folder,prefix='preset-',suffix='.tmp',delete=False) as t:
                    temp=Path(t.name)
                    t.write(content)
                    t.flush()
                    os.fsync(t.fileno())
                check(temp.read_bytes()==content,'The staged save failed to verify.')
                require_closed()
                check(self.path.resolve()==self.path and self.path.read_bytes()==old,'Save changed before writing.')
                os.replace(temp,self.path)
            finally:
                if temp is not None and temp.exists():temp.unlink()
        replace(self.raw,new)
        try:
            actual,rows=savecodec.read(self.path,self.game)
            check(actual==new and rows==updated,'Import verification failed.')
            # Compare the same native appearance bytes used by Recon Squad
            # Studio, including the exact float32 bits of all 190 parameters.
            saved=snapshot._encode(rows[slot])
            check(saved==expected,'The saved appearance differs from the original.')
        except Exception:
            if self.path.read_bytes()==new:replace(new,self.raw)
            raise
        self.raw,self.rows=actual,rows
        self.looks[slot]=saved
        return backup

