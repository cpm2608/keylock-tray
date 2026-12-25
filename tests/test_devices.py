"""Pruebas unitarias para la detección de teclados y utilidades de KeyLock."""

import unittest

from keylock.devices import parse_input_devices

SAMPLE_PROC_INPUT = """
I: Bus=0011 Vendor=0001 Product=0001 Version=ab83
N: Name="AT Translated Set 2 keyboard"
P: Phys=isa0060/serio0/input0
S: Sysfs=/devices/platform/i8042/serio0/input/input0
U: Uniq=
H: Handlers=sysrq kbd event0 leds
B: PROP=0
B: EV=120013
B: KEY=402000000 3803078f800d001 feffffdfffefffff fffffffffffffffe
B: MSC=10
B: LED=7

I: Bus=0018 Vendor=06cb Product=ce44 Version=0100
N: Name="SYNA30B2:00 06CB:CE44 Touchpad"
P: Phys=i2c-SYNA30B2:00
S: Sysfs=/devices/pci0000:00/input/input5
U: Uniq=
H: Handlers=mouse1 event5
B: PROP=5
B: EV=1b
B: KEY=e520 10000 0 0 0 0
B: ABS=2e0800000000003
B: MSC=20

I: Bus=0019 Vendor=0000 Product=0001 Version=0000
N: Name="Power Button"
P: Phys=PNP0C0C/button/input0
S: Sysfs=/devices/LNXSYSTM:00/input/input2
U: Uniq=
H: Handlers=kbd event2
B: PROP=0
B: EV=3
B: KEY=10000000000000 0

I: Bus=0003 Vendor=046d Product=c52b Version=0111
N: Name="Logitech USB Receiver Mouse"
P: Phys=usb-0000:00:14.0-2/input1:1
S: Sysfs=/devices/pci0000:00/input/input7
U: Uniq=
H: Handlers=mouse2 event7
B: PROP=0
B: EV=17
B: KEY=ffff0000 0 0 0 0
B: REL=1943
B: MSC=10

I: Bus=0003 Vendor=1a2c Product=2124 Version=0110
N: Name="USB Keyboard"
P: Phys=usb-0000:00:14.0-3/input0
S: Sysfs=/devices/pci0000:00/input/input9
U: Uniq=
H: Handlers=sysrq kbd event9 leds
B: PROP=0
B: EV=120013
B: KEY=1000000000007 ff9f207ac14057ff febeffdfffefffff fffffffffffffffe
B: MSC=10
B: LED=7
"""


class TestParseInputDevices(unittest.TestCase):
    def test_detects_only_real_keyboards(self):
        devices = parse_input_devices(SAMPLE_PROC_INPUT)
        paths = [d.event_path for d in devices]
        names = [d.name for d in devices]
        self.assertEqual(paths, ["/dev/input/event0", "/dev/input/event9"])
        self.assertEqual(names, ["AT Translated Set 2 keyboard", "USB Keyboard"])

    def test_empty_input(self):
        self.assertEqual(parse_input_devices(""), [])


if __name__ == "__main__":
    unittest.main()
