import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import g81_service_read as reader
import g81_usb_probe as probe


class UsbReadTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.enterContext(contextlib.redirect_stderr(io.StringIO()))

    def invoke(self, transport, *args):
        with patch.object(reader.Transport, "open", return_value=transport), patch.object(
            sys, "argv", ["g81_service_read", *args]
        ):
            return reader.main()

    def test_usb_probe_requires_service_mode(self):
        entry = {"vid": probe.PANASONIC_VID, "pid": 0x2372}
        with patch.object(probe, "via_ioreg", return_value=[entry]):
            self.assertEqual(probe.main(), 1)

    def fake_usb(self, devices):
        backend = ModuleType("libusb_package")
        backend.get_libusb1_backend = Mock()
        core = ModuleType("usb.core")
        core.USBError = OSError
        core.find = Mock(return_value=devices)
        usb = ModuleType("usb")
        usb.core = core
        return patch.dict(sys.modules, {"libusb_package": backend, "usb": usb, "usb.core": core})

    def test_transport_refuses_ambiguous_service_devices(self):
        devices = [Mock(), Mock()]
        with self.fake_usb(devices):
            with self.assertRaisesRegex(RuntimeError, r"found 2"):
                reader.Transport.open()
        for device in devices:
            device.get_active_configuration.assert_not_called()

    def test_transport_does_not_combine_endpoints_from_different_interfaces(self):
        other = MagicMock(bInterfaceClass=0, bInterfaceSubClass=0, bInterfaceProtocol=0,
                          bAlternateSetting=0)
        other.__iter__.return_value = iter([SimpleNamespace(bEndpointAddress=0x82, bmAttributes=2)])
        service = MagicMock(bInterfaceClass=0xFF, bInterfaceSubClass=0xA0,
                            bInterfaceProtocol=0xB0, bAlternateSetting=0)
        service.__iter__.return_value = iter([SimpleNamespace(bEndpointAddress=0x01, bmAttributes=2)])
        device = Mock()
        device.get_active_configuration.return_value = [other, service]
        with self.fake_usb([device]):
            with self.assertRaisesRegex(RuntimeError, r"endpoints"):
                reader.Transport.open()

    def test_unexpected_probe_value_is_a_failure(self):
        transport = Mock()
        transport.read_half.return_value = 0x0001
        self.assertEqual(self.invoke(transport, "--check"), 1)

    def test_tolerant_reads_preserve_partial_results_but_fail(self):
        transport = Mock()
        transport.read_half.side_effect = [OSError("test"), 18]
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "reads.json"
            rc = self.invoke(transport, "--read", "2", "--read", "4", "--tolerant", "--out", str(output))
            self.assertEqual(rc, 1)
            result = json.loads(output.read_text())
            self.assertEqual(result["values"], {"0x00000004": 18})
            self.assertEqual(result["errors"], {"0x00000002": "test"})
