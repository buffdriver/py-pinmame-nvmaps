"""Read-only Stern SPIKE-1 decoder, from PinRead approved baseline dbd5915.
https://github.com/buffdriver/PinRead/tree/baseline/spike1-championships

MIT License

Copyright (c) 2026 PinRead contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

import re
import sys
import zlib

RANKS = ['Grand Champion', 'First Place', 'Second Place', 'Third Place', 'Fourth Place']
SPIKE_ROMS = {'gbust_117','gbust_117h','got_137','got_137h','kiss15_141','kiss15_141h','pabst_101','wnbjm_155'}
class DecodeError(ValueError): pass

def u(data, off, size=4):
    if off < 0 or off + size > len(data):
        raise DecodeError('Truncated integer')
    return int.from_bytes(data[off:off+size], 'little')

def spike_files(data):
    """Parse observed S1ST v1 / S1NV v1 filesystem, ignoring outer trailing state."""
    if data[:5] != b'S1ST\x01' or data[9:14] != b'S1NV\x01':
        raise DecodeError('Unsupported SPIKE container version')
    end = 9 + u(data, 5)
    if not 14 <= end <= len(data): raise DecodeError('Invalid S1NV length')
    p, files = 14, {}
    while p < end:
        if p + 3 > end: raise DecodeError('Truncated entry header')
        kind, n = data[p], u(data,p+1,2)
        p += 3
        if kind not in (1,2) or not n or p+n+4 > end:
            raise DecodeError('Invalid filesystem entry')
        name = data[p:p+n].decode('ascii')
        p += n
        size = u(data,p); p += 4
        if p+size > end or (kind == 2 and size): raise DecodeError('Invalid file length')
        if kind == 1:
            if name in files: raise DecodeError('Duplicate embedded path')
            files[name] = (p,data[p:p+size])
        p += size
    return files

def score_block(blob, base):
    if blob[:4] != b'NFI2' or u(blob,4)+8 != len(blob):
        raise DecodeError('Invalid NFI2 header')
    signature = b'NMEM'
    matches=[]
    for m in re.finditer(signature,blob):
        p=m.start()
        if blob[p+8:p+12] == bytes.fromhex('dd2004ee'): matches.append(p)
    if len(matches)!=1: raise DecodeError('Expected one LKRAM score block')
    p=matches[0]; length=u(blob,p+4); stride=u(blob,p+12); count=u(blob,p+16)
    if stride not in (32,40) or not 6<=count<=256 or length!=12+stride*count or p+8+length>len(blob):
        raise DecodeError('Unsupported score record dimensions')
    rows=[]
    for i in range(count):
        off=p+20+i*stride; r=blob[off:off+stride]
        if not any(r): continue
        checkoff=28 if stride==32 else 32
        if (sum(r[:checkoff])+u(r,checkoff,2)) & 0xffff != 0xffff:
            raise DecodeError(f'Score checksum mismatch at slot {i}')
        name=r[:24].split(b'\0',1)[0]
        if not name or any(c<32 or c>126 for c in name):
            raise DecodeError(f'Invalid initials at slot {i}')
        score=u(r,24,4 if stride==32 else 8)
        # Slot 0 is empty in all samples. Do not assign a semantic label to it.
        label=RANKS[i-1] if 1<=i<=5 else f'Unmapped record {i}'
        rows.append(dict(slot=i,label=label,initials=name.decode('ascii'),score=score,
                         offset=base+off,record_checksum='valid'))
    return rows,stride,count

# Exact-ROM, namespace- and shape-gated labels. No fixed NMEM offset:
# Pro and LE use the same score records at different LKRAM offsets.
KISS_NAMESPACES = {'kiss15_141': 'KISS', 'kiss15_141h': 'KISS_LE'}
KISS_CHAMPIONSHIPS = {
    6: ('City Combo Champion', 'combos'),
    7: ("Heaven's on Fire Champion", 'points'),
    8: ('KISS Army Champion', 'points'),
    9: ('Rock City Champion', 'points'),
}


GHOSTBUSTERS_NAMESPACES = {'gbust_117': 'ghostbusters_pro', 'gbust_117h': 'ghostbusters_le'}
GHOSTBUSTERS_CHAMPIONSHIPS = {
    6: ('Gozer Champion', 'points'),
    7: ('Terror Dog Champion', 'points'),
    8: ('Super Jackpot Champion', 'points'),
    9: ('Loopin Supers Champion', 'loops'),
    10: ('Storage Facility Champion', 'points'),
    11: ('Mass Hysteria Champion', 'points'),
    12: ('Midnight Madness Champion', 'points'),
    13: ('Are You a God? Champion', 'points'),
    14: ('God Mode Champion', 'points'),
}


GOT_NAMESPACES = {'got_137': 'GOT', 'got_137h': 'GOT_LE'}
GOT_CHAMPIONSHIPS = {
    6: ('Targaryen Champion', 'points'),
    7: ('Stark Champion', 'points'),
    8: ('Baratheon Champion', 'points'),
    9: ('Greyjoy Champion', 'points'),
    10: ('Lannister Champion', 'points'),
    11: ('Martell Champion', 'points'),
    12: ('Tyrell Champion', 'points'),
    13: ('Winter Is Coming Champion', 'points'),
    14: ('Winter Has Come Champion', 'points'),
    15: ('Hand of the King Champion', 'points'),
    16: ('Iron Throne Champion', 'points'),
    17: ('Midnight Madness Champion', 'points'),
}
# Midnight Madness is not displayed in the observed attract cycle; append it.
GOT_DISPLAY_SLOTS = (6, 7, 8, 10, 9, 12, 11, 13, 14, 15, 16, 17)


def identify_spike_championships(rows, rom, source, stride, count):
    """Annotate only corroborated exact-ROM championship records."""
    if rom in KISS_NAMESPACES:
        namespace, expected_count, mapping = KISS_NAMESPACES[rom], 10, KISS_CHAMPIONSHIPS
    elif rom in GHOSTBUSTERS_NAMESPACES:
        namespace, expected_count, mapping = GHOSTBUSTERS_NAMESPACES[rom], 15, GHOSTBUSTERS_CHAMPIONSHIPS
    elif rom in GOT_NAMESPACES:
        namespace, expected_count, mapping = GOT_NAMESPACES[rom], 18, GOT_CHAMPIONSHIPS
    else:
        return []
    if (not source.startswith(f'/data/nv/{namespace}/LKRAM/')
            or (stride, count) != (40, expected_count)):
        return []
    modes = []
    for row in rows:
        if row['slot'] not in mapping:
            continue
        label, unit = mapping[row['slot']]
        row.update(label=label, unit=unit, championship=True)
        if unit in ('combos', 'loops'):
            suffix = unit[:-1] if row['score'] == 1 else unit
            row['formatted'] = f"{row['score']:,} {suffix.upper()}"
        modes.append(row)
    return modes


def read_spike(data, copy=None, rom=None):
    """Select the highest numbered valid LKRAM generation (observed save order)."""
    files=spike_files(data); candidates=[]; rejected=[]; history=[]
    entries=[(name,base,blob) for name,(base,blob) in files.items()
             if re.fullmatch(r'/data/nv/[^/]+/LKRAM/[0-9]{8}',name)]
    if len({name.rsplit('/',1)[0] for name,_,_ in entries})>1:
        raise DecodeError('Multiple LKRAM namespaces; cannot establish save order')
    entries.sort(key=lambda entry: int(entry[0].rsplit('/',1)[-1]))
    for name,base,blob in entries:
        generation=int(name.rsplit('/',1)[-1])
        if copy is not None and name.rsplit('/',1)[-1] != copy: continue
        try:
            crc=files.get(name+'.crc32',(0,b''))[1]
            if len(crc)!=4 or u(crc,0)!=zlib.crc32(blob): raise DecodeError('Embedded CRC32 mismatch')
            rows,stride,count=score_block(blob,base)
            identify_spike_championships(rows,rom,name,stride,count)
            candidates.append((name,rows,stride,count,generation))
            history.append(dict(source=name,generation=generation,status='valid',rows=rows))
        except DecodeError as e:
            rejected.append(f'{name}: {e}')
            history.append(dict(source=name,generation=generation,status='invalid',error=str(e)))
    if not candidates:
        raise DecodeError('No valid SPIKE score block. '+ '; '.join(rejected))
    name,rows,stride,count,generation=candidates[-1]
    modes=[row for row in rows if row.get('championship')]
    warnings=['Rank labels for slots 1–5 are inferred; verify against attract mode.']
    if any(row['slot'] not in range(1,6) and not row.get('championship') for row in rows):
        warnings.append('Unidentified special records are hidden from normal output.')
    if copy is None:
        warnings.append('Selected highest-numbered valid LKRAM generation; save order inferred from samples.')
        if any(h['generation']>generation for h in history):
            warnings.append('WARNING: newer generation invalid; selected older valid copy. Scores may be stale.')
    else:
        warnings.append('Explicit copy selection; scores may be historical.')
    if not rows:
        warnings.append('Selected generation has no populated score records; older scores not substituted.')
    warnings.extend(rejected)
    return dict(backend='spike1',status='ok',source=name,generation=generation,
                selection='explicit' if copy is not None else 'highest-valid-generation',
                record_size=stride,record_count=count,valid_copies=[c[0] for c in candidates],
                copy_history=history,warnings=warnings,rows=rows,**({'modes':modes} if modes else {}))

class SpikeNVRAM:
    """Read-only score reader for supported SPIKE-1 PinMAME containers.

    Unlike ParseNVRAM, this format does not use fixed offsets in a flat map.
    The result retains physical slots and validation diagnostics.
    """

    def __init__(self, rom, nvram):
        if rom not in SPIKE_ROMS:
            raise DecodeError(f'Unsupported SPIKE ROM: {rom}')
        self.result = read_spike(bytes(nvram), rom=rom)

    def high_scores(self, section='high_scores', short_labels=False):
        """Return formatted entries using the upstream high_scores convention."""
        if section == 'high_scores':
            rows = [row for row in self.result['rows'] if 1 <= row['slot'] <= 5]
        elif section == 'mode_champions':
            rows = self.result.get('modes', [])
            if any(self.result['source'].startswith(f'/data/nv/{ns}/LKRAM/')
                   for ns in GOT_NAMESPACES.values()):
                positions = {slot: i for i, slot in enumerate(GOT_DISPLAY_SLOTS)}
                rows = sorted(rows, key=lambda row: positions[row['slot']])
        else:
            return []
        return [f"{row['label']}: {row['initials']}  "
                + (row.get('formatted') or f"{row['score']:,}") for row in rows]

    def dump(self):
        """Print the known score sections; report invalid generations to stderr."""
        for section, label in [('high_scores', 'High Scores'),
                               ('mode_champions', 'Mode Champions')]:
            scores = self.high_scores(section)
            if scores:
                print('\n' + label)
                print('-' * len(label))
                print('\n'.join(scores))
        for warning in self.result['warnings']:
            if warning.startswith('WARNING:'):
                print(warning, file=sys.stderr)
