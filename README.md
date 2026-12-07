# Python samples for PinMAME NVRAM Maps

This small project contains some Python code to parse NVRAM (`.nv`)
files from PinMAME, using JSON-based mapping files from [Tom Logic's Pinball
Memory Maps](https://github.com/tomlogic/pinball-memory-maps) project.

The project currently includes a Python program (`nvram_parser.py`) that
works as a standalone application to dump a parsed `.nv` file, or as a
class (ParseNVRAM) you can use from other programs.

This project started in October 2015, and should be considered "alpha"
quality.  The JSON file format may change over time, in addition to the
ParseNVRAM class in this project.

## Stern SPIKE-1 scores (read-only)

The native SPIKE-1 decoder is based on the MIT-licensed
[PinRead research baseline](https://github.com/buffdriver/PinRead/tree/baseline/spike1-championships)
(commit `dbd5915`). It handles the embedded filesystem, checksummed save
generations and score records rather than assuming a flat memory map.

Supported ROMs: `kiss15_141`, `kiss15_141h`, `gbust_117`, `gbust_117h`,
`got_137`, `got_137h`, `pabst_101`, and `wnbjm_155`.

```sh
python3 nvram_parser.py --nvram got_137h.nv --dump
```

For a renamed snapshot, supply the exact ROM with `--rom`. Explicit
`--map` requests continue to use the existing JSON-map parser.

For programmatic use:

```python
from spike_parser import SpikeNVRAM

with open('got_137h.nv', 'rb') as f:
    reader = SpikeNVRAM('got_137h', f.read())
print(reader.high_scores())
print(reader.high_scores('mode_champions'))
```

Ranked scores and mode champions are kept separate; quantity-based
championships retain their units. Game of Thrones mode champions follow
observed DMD order, with the non-displayed Midnight Madness record
appended. Three non-displayed Pro labels are corroborated by matching LE
layouts and controlled LE resets, not independent Pro resets. The
highest-numbered valid generation is selected (wraparound is not yet
verified); a fallback to an older generation emits a warning. The
`result` dictionary exposes physical slots and validation diagnostics.
This is a read-only score reader, not a SPIKE audit or adjustment editor.

## License

This project is licensed under the GNU Lesser General Public License
v3.0 (LGPL).  LGPL requires that derived works be licensed under the
same license, but works that only link to it do not fall under this
restriction.
