import io
import random
import unittest
from bindings import pack, unpack, validate_stream

class BindingTests(unittest.TestCase):
    def test_roundtrip(self):
        rng = random.Random(42)
        for _ in range(1000):
            w = [rng.random() for _ in range(3)]
            data = pack((0,10,65535),w,65536)
            self.assertEqual(len(data),8)
            ids,q = unpack(data,65536)
            self.assertEqual(ids,(0,10,65535))
            self.assertAlmostEqual(sum(q),1)
            for a,b in zip(w,q):
                self.assertLessEqual(abs(a/sum(w)-b),1/255)
    def test_invalid(self):
        for data in (b"", b"\x00"*9, b"\x00"*6+b"\xff\xff"):
            with self.assertRaises(ValueError):
                validate_stream(io.BytesIO(data),1,1)
    def test_zero(self):
        with self.assertRaises(ValueError):
            pack((0,0,0),(0,0,0),1)

if __name__ == "__main__":
    unittest.main()
