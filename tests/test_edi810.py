import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import unittest
from marlinspike.parsers.edi810 import parse_edi810_content, parse_edi810_to_markdown


SAMPLE_EDI810 = """
ISA*00*          *00*          *ZZ*SYSCO          *ZZ*HARBORSIDE     *260817*1200*U*00401*000000001*0*P*>~
GS*IN*SYSCO*HARBORSIDE*20260817*1200*1*X*004010~
ST*810*0001~
BIG*20260817*INV-994812*20260817*PO-4471~
N1*SU*US Foods Inc~
IT1*1*12*CA*45.50**VN*SKU-88219*CB*Romaine Cases~
IT1*2*8*EA*1.80**VN*SKU-11204*CB*Burger Patties 6oz~
TDS*60040~
CTT*2~
SE*8*0001~
GE*1*1~
IEA*1*000000001~
"""


class TestEDI810Parser(unittest.TestCase):
    def test_parse_edi810_content(self):
        data = parse_edi810_content(SAMPLE_EDI810)
        self.assertEqual(data["vendor_name"], "US Foods Inc")
        self.assertEqual(data["invoice_number"], "INV-994812")
        self.assertEqual(data["total_amount"], 600.40)
        self.assertEqual(data["item_count"], 2)
        self.assertEqual(len(data["line_items"]), 2)
        self.assertEqual(data["line_items"][0]["item_name"], "Romaine Cases")
        self.assertEqual(data["line_items"][0]["extended_cost"], 546.00)

    def test_parse_edi810_to_markdown(self):
        md = parse_edi810_to_markdown(SAMPLE_EDI810)
        self.assertIn("US Foods Inc", md)
        self.assertIn("INV-994812", md)
        self.assertIn("Romaine Cases", md)


if __name__ == "__main__":
    unittest.main()
