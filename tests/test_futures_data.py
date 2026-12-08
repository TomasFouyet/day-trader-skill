"""trader-analyst/futures_data.py: Dukascopy's index CFD day files -> 5 minute bars for the box studies."""

import datetime
import lzma
import struct
import unittest

from _load import load

fd = load("trader-analyst", "futures_data")
DAY = datetime.date(2026, 11, 24)


def day_raw(rows):
    """rows: (seconds from 00:00 UTC, o, h, l, c, v) in points -> a compressed day file like Dukascopy's."""
    data = b"".join(struct.pack(">5if", t, o, c, l, h, v) for t, o, h, l, c, v in rows)
    return lzma.compress(data, format=lzma.FORMAT_ALONE)


class Decode(unittest.TestCase):
    def test_decode_and_scale(self):
        raw = day_raw([(14 * 3600, 20000123, 20001000, 19999000, 20000500, 1.5)])
        (t, o, h, l, c, v), = fd.decode(raw, DAY, 1000)
        self.assertEqual(fd.ny(t), datetime.datetime(2026, 11, 24, 9, 0))   # 14:00 UTC is 09:00 New York (winter)
        self.assertEqual((o, h, l, c), (20000.123, 20001.0, 19999.0, 20000.5))
        self.assertEqual(fd.decode(b"", DAY, 1000), [])

    def test_five_minute_bars(self):
        t0 = 1795000000 - 1795000000 % 300
        bars = fd.to_5m([(t0 + 60 * k, 10 + k, 11 + k, 9 + k, 10.5 + k, 1.0) for k in range(7)])
        self.assertEqual(len(bars), 2)
        self.assertEqual(bars[0], [t0, 10, 15, 9, 14.5, 5.0])
        self.assertEqual(bars[1][1], 15)

    def test_scale_from_the_futures_price(self):
        self.assertEqual(fd.pick_scale(21050123, 21080.0), 1000)
        self.assertEqual(fd.pick_scale(6812, 6815.25), 1)

    def test_chart_doc_reads_back(self):
        scan = fd.ny.__globals__.get("scan") or __import__("scan")
        doc = fd.chart_doc("NQ", [[1795000200, 1.0, 2.0, 0.5, 1.5, 3.0]])
        s = scan.parse_chart(doc, "NQ")
        self.assertEqual((s["t"], s["o"], s["h"], s["l"], s["c"]), ([1795000200], [1.0], [2.0], [0.5], [1.5]))

    def test_box_and_first_breakout(self):
        # New York 09:00-09:30 box 99-101; 09:45 closes above
        base = int((datetime.datetime(2026, 11, 24, 14, 0) - datetime.datetime(1970, 1, 1)).total_seconds())
        bars = [(base + 300 * k, 100, 101 if k == 0 else 100.5, 99 if k == 1 else 99.5, 100) for k in range(6)]
        bars += [(base + 300 * 6, 100, 100.6, 99.6, 100.2), (base + 300 * 9, 100.5, 101.8, 100.5, 101.5)]
        (d, (hi, lo, k)), = fd.box_day(bars).items()
        self.assertEqual((d, hi, lo, k), (DAY, 101, 99, 1))


if __name__ == "__main__":
    unittest.main()
