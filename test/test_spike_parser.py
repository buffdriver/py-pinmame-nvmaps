"""Synthetic SPIKE-1 score containers; no game binaries or private saves."""
import contextlib
import io
import struct
import unittest
import zlib

from spike_parser import DecodeError, SpikeNVRAM


LAYOUTS = [('kiss15_141', 'KISS', 40, 10), ('kiss15_141h', 'KISS_LE', 40, 10),
           ('gbust_117', 'ghostbusters_pro', 40, 15), ('gbust_117h', 'ghostbusters_le', 40, 15),
           ('got_137', 'GOT', 40, 18), ('got_137h', 'GOT_LE', 40, 18),
           ('pabst_101', 'can_crusher', 32, 6), ('wnbjm_155', 'WN', 32, 6)]


def blob(stride, count, top=123456, quantity=2, corrupt=False, empty=False):
    rows = bytearray(stride * count)
    for slot in range(1, count):
        if empty:
            continue
        value = quantity if slot in (6, 9) else top - slot + 1
        width = 8 if stride == 40 else 4
        payload = b'ABC'.ljust(24, b'\0') + value.to_bytes(width, 'little')
        check = 65535 - sum(payload)
        if corrupt and slot == count - 1:
            check ^= 1
        row = payload + struct.pack('<H', check)
        rows[slot * stride:slot * stride + len(row)] = row
    block = b'NMEM' + struct.pack('<I', 12 + len(rows)) + bytes.fromhex('dd2004ee')
    block += struct.pack('<II', stride, count) + rows
    return b'NFI2' + struct.pack('<I', len(block)) + block


def container(namespace, *blobs):
    fs = bytearray(b'S1NV\x01')
    for i, data in enumerate(blobs):
        name = f'/data/nv/{namespace}/LKRAM/{i:08d}'.encode('ascii')
        for path, value in ((name, data), (name + b'.crc32', struct.pack('<I', zlib.crc32(data)))):
            fs += struct.pack('<BH', 1, len(path)) + path + struct.pack('<I', len(value)) + value
    return b'S1ST\x01' + struct.pack('<I', len(fs)) + fs


class SpikeTests(unittest.TestCase):
    def test_all_eight_roms(self):
        for rom, namespace, stride, count in LAYOUTS:
            with self.subTest(rom=rom):
                data = bytearray(container(namespace, blob(stride, count)))
                before = bytes(data)
                reader = SpikeNVRAM(rom, data)
                self.assertEqual(5, len(reader.high_scores()))
                self.assertEqual(count - 6, len(reader.high_scores('mode_champions')))
                self.assertEqual(list(range(1, count)), [r['slot'] for r in reader.result['rows']])
                self.assertEqual(before, data)
                self.assertIn('123,456', reader.high_scores()[0])

    def test_quantities_and_order(self):
        for quantity in (0, 1, 12):
            for rom, namespace, count, unit in [('kiss15_141', 'KISS', 10, 'COMBO'),
                                               ('gbust_117h', 'ghostbusters_le', 15, 'LOOP')]:
                reader = SpikeNVRAM(rom, container(namespace, blob(40, count, quantity=quantity)))
                self.assertTrue(any(s.endswith(f'{quantity} {unit}' + ('' if quantity == 1 else 'S'))
                                    for s in reader.high_scores('mode_champions')))
        reader = SpikeNVRAM('got_137', container('GOT', blob(40, 18)))
        labels = [s.split(':')[0] for s in reader.high_scores('mode_champions')]
        self.assertEqual(['Targaryen Champion', 'Stark Champion', 'Baratheon Champion',
                          'Lannister Champion', 'Greyjoy Champion', 'Tyrell Champion',
                          'Martell Champion', 'Winter Is Coming Champion', 'Winter Has Come Champion',
                          'Hand of the King Champion', 'Iron Throne Champion', 'Midnight Madness Champion'], labels)
        self.assertEqual(list(range(6, 18)), [r['slot'] for r in reader.result['modes']])

    def test_generation_and_checksums(self):
        good = blob(40, 10)
        corrupt = blob(40, 10, corrupt=True)
        reader = SpikeNVRAM('kiss15_141', container('KISS', good, corrupt))
        self.assertEqual(0, reader.result['generation'])
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
            reader.dump()
        self.assertIn('newer generation invalid', err.getvalue())
        reader = SpikeNVRAM('kiss15_141', container('KISS', good, blob(40, 10, top=500)))
        self.assertIn('500', reader.high_scores()[0])
        reader = SpikeNVRAM('kiss15_141', container('KISS', good, blob(40, 10, empty=True)))
        self.assertEqual([], reader.high_scores())
        with self.assertRaises(DecodeError):
            SpikeNVRAM('kiss15_141', container('KISS', corrupt))
        bad_crc = bytearray(container('KISS', good))
        bad_crc[-1] ^= 1
        with self.assertRaises(DecodeError):
            SpikeNVRAM('kiss15_141', bad_crc)
        with self.assertRaises(DecodeError):
            SpikeNVRAM('kiss15_141', container('KISS', good)[:-1])

    def test_mapping_gates(self):
        for namespace, stride, count in [('KISS_LE', 40, 10), ('KISS', 32, 10), ('KISS', 40, 11)]:
            reader = SpikeNVRAM('kiss15_141', container(namespace, blob(stride, count)))
            self.assertEqual([], reader.high_scores('mode_champions'))
            self.assertEqual(5, len(reader.high_scores()))
        with self.assertRaises(DecodeError):
            SpikeNVRAM('unknown', container('KISS', blob(40, 10)))


if __name__ == '__main__':
    unittest.main()
