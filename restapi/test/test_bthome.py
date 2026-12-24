import unittest

import iot_lib_bthome as bthome

#
# Decoder without database: python -m unittest test_bthome
#

class TestBTHomeDecoder(unittest.TestCase):
    def test_thermometer(self):
        self.assertEqual(bthome.decode("4000ee01642e3a45e900"),
            {"packet_id": 238, "battery": 100, "humidity": 58, "temperature": 23.3})

    def test_negative_temperature(self):
        self.assertEqual(bthome.decode("4045f1ff"), {"temperature": -1.5})
        self.assertEqual(bthome.decode("40020cfe"), {"temperature": -5.0})

    def test_window_contact(self):
        # rotation (0x3F) is skipped
        self.assertEqual(bthome.decode("4400440164050000002d013f0000"),
            {"packet_id": 68, "battery": 100, "illuminance": 0.0, "window": 1})

    def test_motion(self):
        self.assertEqual(bthome.decode("44000a016405803e002101"),
            {"packet_id": 10, "battery": 100, "illuminance": 160.0, "motion": 1})

    def test_buttons_of_wall_switch(self):
        # real packet of a Shelly BLU Wall Switch 4, third button held
        self.assertEqual(bthome.decode("4400aa01643a003a003afe3a00"),
            {"packet_id": 170, "battery": 100, "buttons": [0, 0, 254, 0]})

    def test_dimmer_is_skipped(self):
        self.assertEqual(bthome.decode("443c000164"), {"battery": 100})
        self.assertEqual(bthome.decode("443c01050164"), {"battery": 100})

    def test_unknown_object_keeps_values_before(self):
        self.assertEqual(bthome.decode("400164ee0102"), {"battery": 100})

    def test_encrypted(self):
        with self.assertRaises(bthome.BTHomeEncrypted):
            bthome.decode("41a47266c95f73")

    def test_invalid(self):
        for payload in (None, 5, "", "zz", "2001", "4045f1", "4001"):
            with self.assertRaises(bthome.BTHomeError):
                bthome.decode(payload)

if __name__ == '__main__':
    unittest.main()
