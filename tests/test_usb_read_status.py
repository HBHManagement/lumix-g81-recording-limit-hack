import contextlib
import errno
import inspect
import io
import json
import os
from pathlib import Path
import plistlib
import signal
import subprocess
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import g81_service_read as reader
import g81_usb_probe as probe
import new_outputs


class UsbInventoryTests(unittest.TestCase):
    def test_probe_discards_stdout_from_failed_inventory_commands(self):
        ioreg = ('+-o Failed ioreg camera <class IOUSBHostDevice>\n'
                 '  "idVendor" = 1242\n  "idProduct" = 9072\n')
        for ioreg_status, profiler_status in ((1, 0), (1, 2), (0, 2)):
            with self.subTest(ioreg_status=ioreg_status, profiler_status=profiler_status):
                profiler_name = "Working profiler camera" if profiler_status == 0 else "Failed profiler camera"
                profiler = json.dumps({"SPUSBDataType": [
                    {"_name": profiler_name, "vendor_id": "0x04da", "product_id": "0x2370"}
                ]})
                responses = [
                    subprocess.CompletedProcess("ioreg", ioreg_status, ioreg if ioreg_status else "", "ioreg failure"),
                    subprocess.CompletedProcess("system_profiler", profiler_status, profiler, "profiler failure"),
                ]
                with patch.object(probe.subprocess, "run", side_effect=responses) as run, \
                     contextlib.redirect_stdout(io.StringIO()) as stdout, contextlib.redirect_stderr(io.StringIO()) as stderr:
                    self.assertEqual(probe.main([]), int(profiler_status != 0))
                self.assertEqual([call.args[0][0] for call in run.call_args_list], ["ioreg", "system_profiler"])
                self.assertNotIn("Failed ioreg camera", stdout.getvalue())
                self.assertNotIn("Failed profiler camera", stdout.getvalue())
                if ioreg_status:
                    self.assertIn("ioreg USB inventory: exit status 1: ioreg failure", stderr.getvalue())
                if profiler_status:
                    self.assertIn("system_profiler USB inventory: exit status 2: profiler failure", stderr.getvalue())
                    self.assertIn("found 0", stderr.getvalue())
                else:
                    self.assertIn("Working profiler camera", stdout.getvalue())

    def test_ioreg_preserves_names_and_rejects_two_service_devices_with_tree_prefixes(self):
        for prefix in ("    ", "  | ", "  | |   "):
            raw = (
                "+-o Controller  <class IOUSBHostDevice>\n"
                "    +-o Fixture camera A  <class IOUSBHostDevice>\n"
                '      "idVendor" = 1242\n'
                '      "idProduct" = 9072\n'
                f"{prefix}+-o Fixture camera B  <class IOUSBHostDevice>\n"
                f'{prefix}  "idVendor" = 1242\n'
                f'{prefix}  "idProduct" = 9072\n'
            )
            with self.subTest(prefix=prefix), patch.object(probe, "run", return_value=raw), \
                 contextlib.redirect_stdout(io.StringIO()) as stdout, contextlib.redirect_stderr(io.StringIO()) as stderr:
                devices = probe.via_ioreg()
                self.assertEqual([(device["name"], device["vid"], device["pid"]) for device in devices], [
                    ("Fixture camera A", probe.PANASONIC_VID, probe.SERVICE_PID),
                    ("Fixture camera B", probe.PANASONIC_VID, probe.SERVICE_PID),
                ])
                self.assertEqual(probe.main([]), 1)
                self.assertIn("Fixture camera A", stdout.getvalue())
                self.assertIn("Fixture camera B", stdout.getvalue())
                self.assertIn("found 2", stderr.getvalue())

    def test_probe_reports_malformed_profiler_inventory_without_a_traceback(self):
        for raw in ('[]', '{"SPUSBDataType": null}', '{"SPUSBDataType": {}}', 'not an inventory'):
            with self.subTest(raw=raw), patch.object(probe, "via_ioreg", return_value=[]), \
                 patch.object(probe, "run", return_value=raw), contextlib.redirect_stderr(io.StringIO()) as stderr:
                self.assertEqual(probe.main([]), 1)
            self.assertIn("Could not read the system_profiler USB inventory", stderr.getvalue())

    def test_profiler_accepts_empty_and_nested_inventories_in_json_and_plist(self):
        device = {"_name": "fixture", "vendor_id": "0x04da", "product_id": "0x2370", "_items": 42}
        for inventory, names in (({"SPUSBDataType": []}, []),
                                 ({"SPUSBDataType": [False, {"_items": [device]}]}, ["fixture"])):
            for raw in (json.dumps(inventory), plistlib.dumps(inventory).decode()):
                with self.subTest(raw=raw), patch.object(probe, "run", return_value=raw), \
                     contextlib.redirect_stderr(io.StringIO()) as stderr:
                    self.assertEqual([entry["name"] for entry in probe.via_system_profiler()], names)
                self.assertEqual(stderr.getvalue(), "")


class UsbReadTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.enterContext(contextlib.redirect_stderr(io.StringIO()))
        self.enterContext(patch.object(probe, "via_ioreg", return_value=[]))
        self.enterContext(patch.object(probe, "via_system_profiler", return_value=[]))

    def invoke(self, transport, *args):
        with patch.object(reader.Transport, "open", return_value=transport), patch.object(
            sys, "argv", ["g81_service_read", *args]
        ):
            return reader.main()

    def test_usb_probe_requires_service_mode(self):
        entry = {"vid": probe.PANASONIC_VID, "pid": 0x2372}
        with patch.object(probe, "via_ioreg", return_value=[entry]), patch.object(
            probe, "via_system_profiler", return_value=[entry]
        ):
            self.assertEqual(probe.main([]), 1)

    def test_probe_can_be_imported_from_the_repository_root(self):
        result = subprocess.run([sys.executable, "-B", "-c", "import tools.g81_usb_probe"],
                                cwd=Path(__file__).resolve().parents[1],
                                capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)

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

    def test_transport_configures_only_when_pyusb_reports_configuration_absent(self):
        service = MagicMock(bInterfaceClass=0xFF, bInterfaceSubClass=0xA0,
                            bInterfaceProtocol=0xB0, bAlternateSetting=0)
        service.__iter__.return_value = [
            SimpleNamespace(bEndpointAddress=address, bmAttributes=2) for address in (0x01, 0x82)
        ]
        device = Mock()
        device.get_active_configuration.side_effect = [OSError(None, "Configuration not set"), [service]]
        with self.fake_usb([device]):
            self.assertIs(reader.Transport.open().device, device)
        device.set_configuration.assert_called_once_with()

        for error in (OSError(errno.EACCES, "access denied"), OSError(errno.ENODEV, "gone"),
                      OSError(errno.EIO, "Configuration not set")):
            with self.subTest(error=error):
                device.reset_mock()
                device.get_active_configuration.side_effect = error
                with self.fake_usb([device]), self.assertRaises(OSError) as exc:
                    reader.Transport.open()
                self.assertIs(exc.exception, error)
                device.set_configuration.assert_not_called()

    def test_unexpected_probe_value_is_a_failure(self):
        transport = Mock()
        transport.read_half.return_value = 0x0001
        self.assertEqual(self.invoke(transport, "--check"), 1)

    def test_even_tolerant_reads_stop_before_a_delayed_response_can_be_misattributed(self):
        transport = Mock()
        transport.read_half.side_effect = [18, TimeoutError("test timeout"), 42]
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "reads.json"
            rc = self.invoke(transport, "--read", "2", "--read", "4", "--read", "6",
                             "--tolerant", "--out", str(output))
            self.assertEqual(rc, 1)
            result = json.loads(output.read_text())
            self.assertEqual(result["values"], {"0x00000002": 18})
            self.assertEqual(result["errors"], {"0x00000004": "test timeout"})
        self.assertEqual([call.args for call in transport.read_half.call_args_list], [(2,), (4,)])

    def test_halfword_report_keeps_completed_values_when_ctrl_c_interrupts_a_read(self):
        transport = Mock()

        def read(address):
            if address == 2:
                return 18
            signal.raise_signal(signal.SIGINT)

        transport.read_half.side_effect = read
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "reads.json"
            result = self.invoke(transport, "--read", "2", "--read", "4", "--read", "6",
                                 "--out", str(output))
            self.assertEqual(result, 130)
            self.assertEqual(json.loads(output.read_text()), {
                "values": {"0x00000002": 18},
                "errors": {"0x00000004": "Read interrupted"},
                "interrupted": True,
            })
        self.assertEqual([call.args for call in transport.read_half.call_args_list], [(2,), (4,)])

    def test_ctrl_c_distinguishes_attempts_before_and_after_storing_a_repeated_address(self):
        collect = reader.collect_halfwords
        lines, first = inspect.getsourcelines(collect)
        save_line = next(first + index for index, line in enumerate(lines)
                         if line.strip() == "values[key] = (attempt, value)")
        for recorded in (False, True):
            with self.subTest(recorded=recorded), tempfile.TemporaryDirectory() as directory:
                output = Path(directory) / "reads.json"
                transport = Mock()
                transport.read_half.side_effect = [18, 52]
                interrupt_line = save_line + int(recorded)

                def interrupt_store(frame, event, _):
                    if frame.f_code is collect.__code__:
                        if event == "line" and frame.f_lineno == interrupt_line and frame.f_locals["attempt"] == 1:
                            signal.raise_signal(signal.SIGINT)
                        return interrupt_store
                    return None

                previous = sys.gettrace()
                sys.settrace(interrupt_store)
                try:
                    result = self.invoke(transport, "--read", "2", "--read", "2", "--out", str(output))
                finally:
                    sys.settrace(previous)
                self.assertEqual(result, 130)
                self.assertEqual(transport.read_half.call_count, 2)
                report = json.loads(output.read_text())
                self.assertTrue(report["interrupted"])
                self.assertEqual(report["values"], {"0x00000002": 52 if recorded else 18})
                self.assertEqual(report["errors"], {} if recorded else {"0x00000002": "Read interrupted"})

    def test_closed_stdout_keeps_halfword_report_and_read_status(self):
        for final_read in (52, TimeoutError("test timeout")):
            with self.subTest(final_read=final_read), tempfile.TemporaryDirectory() as directory:
                output = Path(directory) / "reads.json"
                transport = Mock()
                transport.read_half.side_effect = [18, final_read]
                with patch.object(sys.stdout, "write", side_effect=BrokenPipeError("test pipe")):
                    result = self.invoke(transport, "--read", "2", "--read", "4", "--out", str(output))
                report = json.loads(output.read_text())
                self.assertEqual(report["values"]["0x00000002"], 18)
                self.assertFalse(report["interrupted"])
                if isinstance(final_read, TimeoutError):
                    self.assertEqual(result, 1)
                    self.assertEqual(report["errors"], {"0x00000004": "test timeout"})
                else:
                    self.assertEqual(result, 0)
                    self.assertEqual(report["values"]["0x00000004"], 52)
                    self.assertEqual(report["errors"], {})

    def test_invalid_cli_read_requests_fail_before_usb_connection(self):
        requests = (
            ("--count", "0"),
            ("--step", "-2"),
            ("--tolerant",),
            ("--read", "4", "--step", "2"),
            ("--section", "4", "--count", "0"),
            ("--section", "4", "--count", "2", "--step", "-2"),
            ("--read", "3"),
            ("--read", "0x100000000"),
            ("--read", "4", "--dump", "0x400"),
            ("--block-check", "0x400", "--pause-ms", "-1"),
            ("--block-check", "0x400", "--pause-ms", "1" + "0" * 400),
            ("--blocks", "0", "--outfile", "missing.bin"),
            ("--pause-ms", "10"),
        )
        for args in requests:
            with self.subTest(args=args), patch.object(reader.Transport, "open") as connect:
                with patch.object(sys, "argv", ["read", *args]), self.assertRaises(SystemExit) as exc:
                    reader.main()
                self.assertEqual(exc.exception.code, 2)
                connect.assert_not_called()

    def test_existing_read_list_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "addresses.txt"
            path.write_text("4\n")
            with patch.object(reader.Transport, "open") as connect, patch.object(
                sys, "argv", ["read", "--read-list", str(path), "--out", str(path)]
            ):
                with self.assertRaises(SystemExit) as exc:
                    reader.main()
            self.assertEqual(exc.exception.code, 2)
            self.assertEqual(path.read_text(), "4\n")
            connect.assert_not_called()

    def test_negative_block_pause_never_sends_a_request(self):
        device = Mock()
        with self.assertRaisesRegex(ValueError, "delay"):
            reader.Transport(device, 1, 2).read_block(0x400, -1)
        device.ctrl_transfer.assert_not_called()
        device.write.assert_not_called()

    def test_short_request_transfer_fails_before_reading_response(self):
        device = Mock()
        device.write.return_value = 1
        with self.assertRaisesRegex(RuntimeError, "Incomplete USB request"):
            reader.Transport(device, 1, 2).read_half(4)
        device.read.assert_not_called()

    def test_missing_report_parent_fails_before_usb_connection(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "missing" / "report.json"
            with patch.object(reader.Transport, "open") as connect, patch.object(
                sys, "argv", ["read", "--read", "4", "--out", str(output)]
            ):
                with self.assertRaises(SystemExit) as exc:
                    reader.main()
            self.assertEqual(exc.exception.code, 2)
            connect.assert_not_called()

    def test_unwritable_report_parent_fails_before_usb_connection(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "report.json"
            with patch.object(new_outputs, "open_staged_file", side_effect=PermissionError("test")), \
                 patch.object(reader.Transport, "open") as connect, \
                 patch.object(sys, "argv", ["read", "--read", "4", "--out", str(output)]):
                with self.assertRaises(SystemExit) as exc:
                    reader.main()
            self.assertEqual(exc.exception.code, 2)
            connect.assert_not_called()

    def test_report_publication_error_allows_retry(self):
        transport = Mock()
        transport.read_half.return_value = 18
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "report.json"
            publish = new_outputs.publish_new_output

            def fail_final_publication(staged, destination, **kwargs):
                if destination == output:
                    raise OSError("test")
                publish(staged, destination, **kwargs)

            with patch.object(new_outputs, "publish_new_output", side_effect=fail_final_publication):
                self.assertEqual(self.invoke(transport, "--read", "4", "--out", str(output)), 1)
            self.assertFalse(output.exists())
            self.assertEqual(self.invoke(transport, "--read", "4", "--out", str(output)), 0)
            self.assertEqual(json.loads(output.read_text())["values"], {"0x00000004": 18})

    def test_report_reservation_is_held_before_usb_connection(self):
        transport = Mock()
        transport.read_half.return_value = 18
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "report.json"

            def connect():
                with self.assertRaisesRegex(OSError, "Could not lock output directory"):
                    new_outputs.write_new_output(output, b"other capture")
                return transport

            with patch.object(reader.Transport, "open", side_effect=connect), \
                 patch.object(sys, "argv", ["read", "--read", "4", "--out", str(output)]):
                self.assertEqual(reader.main(), 0)
            self.assertEqual(json.loads(output.read_text())["values"], {"0x00000004": 18})

    @unittest.skipIf(os.name == "nt", "exclusive rename is used on Windows")
    def test_unavailable_link_support_blocks_report_before_usb(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "report.json"
            unsupported = OSError(errno.ENOTSUP, "test filesystem does not support hard links")
            with patch.object(new_outputs.os, "link", side_effect=unsupported), \
                 patch.object(reader.Transport, "open") as connect, \
                 patch.object(sys, "argv", ["read", "--read", "4", "--out", str(output)]):
                with self.assertRaises(SystemExit) as exc:
                    reader.main()
            self.assertEqual(exc.exception.code, 2)
            connect.assert_not_called()

    def test_probe_rejects_misspelled_descriptor_option(self):
        with patch.object(probe, "via_ioreg") as inventory, self.assertRaises(SystemExit) as exc:
            probe.main(["--descriptor"])
        self.assertEqual(exc.exception.code, 2)
        inventory.assert_not_called()

    def test_inventory_falls_back_when_ioreg_has_only_pc_mode(self):
        pc = {"vid": probe.PANASONIC_VID, "pid": 0x2372}
        service = {"vid": probe.PANASONIC_VID, "pid": probe.SERVICE_PID}
        with patch.object(probe, "via_ioreg", return_value=[pc]), patch.object(
            probe, "via_system_profiler", return_value=[service]
        ):
            self.assertEqual(probe.main([]), 0)

    def test_descriptors_use_pyusb_and_only_the_active_configuration(self):
        inactive = MagicMock(bInterfaceClass=0xFF, bInterfaceSubClass=0xA0,
                             bInterfaceProtocol=0xB0, bAlternateSetting=0,
                             bInterfaceNumber=0)
        inactive.__iter__.return_value = [
            SimpleNamespace(bEndpointAddress=address, bmAttributes=2) for address in (1, 0x82)
        ]
        device = MagicMock()
        device.__iter__.return_value = [[inactive]]
        device.get_active_configuration.side_effect = [[], [inactive]]
        with self.fake_usb([device]), patch.object(probe, "via_ioreg") as inventory, patch.object(
            probe, "via_system_profiler"
        ) as profiler:
            self.assertEqual(probe.main(["--descriptors"]), 1)
            self.assertEqual(probe.main(["--descriptors"]), 0)
        inventory.assert_not_called()
        profiler.assert_not_called()
        device.set_configuration.assert_not_called()
