import contextlib
import importlib.util
import io
import os
import struct
import tempfile
import unittest

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS_DIR = os.path.join(ROOT_DIR, "tools")


def _load_build_sound_bank():
    spec = importlib.util.spec_from_file_location(
        "build_sound_bank", os.path.join(TOOLS_DIR, "build_sound_bank.py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bsb = _load_build_sound_bank()


class VariantDetectionTests(unittest.TestCase):
    def test_detect_variant_in_bytes_recognizes_ban1_marker(self):
        raw = b"\x00" * 64 + b"DUCK_FW_BAN1" + b"\x00" * 64
        self.assertEqual(bsb.detect_variant_in_bytes(raw), "ban_1_no_wifi")

    def test_detect_variant_in_bytes_recognizes_ban2_marker(self):
        raw = b"\x00" * 64 + b"DUCK_FW_BAN2" + b"\x00" * 64
        self.assertEqual(bsb.detect_variant_in_bytes(raw), "ban_2_smart_wifi")

    def test_detect_variant_in_bytes_falls_back_for_legacy_ban2_portal(self):
        raw = b"\x00" * 64 + b"COI-XE-SMART" + b"\x00" * 64
        self.assertEqual(bsb.detect_variant_in_bytes(raw), "ban_2_smart_wifi")

    def test_detect_variant_in_bytes_returns_unknown_without_markers(self):
        raw = b"\x00" * 64 + b"FIRMWARE" + b"\x00" * 64
        self.assertEqual(bsb.detect_variant_in_bytes(raw), "unknown")


class SoundBankTrailerTests(unittest.TestCase):
    def test_build_bank_ban2_writes_boot_and_trigger_trailers(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "bank_ban2.bin")
            with contextlib.redirect_stdout(io.StringIO()):
                bsb.build_sound_bank_for_variant(
                    out,
                    variant="ban_2_smart_wifi",
                    greeting_slot=5,
                    ch_slots=[3, 4, 1],
                    ch_modes=[1, 0, 1],
                    ch_ver=1234,
                )
            with open(out, "rb") as f:
                raw = f.read()
            _magic, _version, count = struct.unpack_from("<IHH", raw, 0)
            header_size = 512 if count <= 11 else 1024

            self.assertEqual(struct.unpack_from("<I", raw, header_size - 8)[0], bsb.BOOT_MAGIC)
            self.assertEqual(raw[header_size - 4], 5)

            ch_off = header_size - bsb.CH_TRAILER_SIZE
            self.assertEqual(raw[ch_off:ch_off + 4], b"CHCF")
            self.assertEqual(list(raw[ch_off + 4:ch_off + 7]), [3, 4, 1])
            self.assertEqual(list(raw[ch_off + 7:ch_off + 10]), [1, 0, 1])
            self.assertEqual(struct.unpack_from("<I", raw, ch_off + 10)[0], 1234)

    def test_build_bank_ban1_disables_boot_greeting(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "bank_ban1.bin")
            with contextlib.redirect_stdout(io.StringIO()):
                bsb.build_sound_bank_for_variant(
                    out,
                    variant="ban_1_no_wifi",
                    greeting_slot=5,
                    ch_slots=[3, 4, 1],
                    ch_modes=[1, 0, 1],
                    ch_ver=1234,
                )
            with open(out, "rb") as f:
                raw = f.read()
            count = struct.unpack_from("<H", raw, 6)[0]
            header_size = 512 if count <= 11 else 1024

            self.assertEqual(struct.unpack_from("<I", raw, header_size - 8)[0], bsb.BOOT_MAGIC)
            self.assertEqual(raw[header_size - 4], bsb.BOOT_SLOT_DISABLED)

    def test_disable_boot_in_binary_bytes_keeps_audio_and_other_header(self):
        count = 18
        header_size = 1024
        raw = bytearray(header_size + 8)
        struct.pack_into("<IHH", raw, 0, bsb.MAGIC, bsb.VERSION, count)
        raw[header_size - 24:header_size - 20] = b"CHCF"
        struct.pack_into("<I", raw, header_size - 8, bsb.BOOT_MAGIC)
        raw[header_size - 4] = 5
        pcm_marker = b"PCMDATA!"
        raw[header_size:] = pcm_marker

        patched = bsb.disable_boot_in_binary_bytes(bytes(raw))

        self.assertEqual(patched[header_size - 4], bsb.BOOT_SLOT_DISABLED)
        self.assertEqual(patched[header_size:], pcm_marker)
        self.assertEqual(patched[:header_size - 4], bytes(raw[:header_size - 4]))

    def test_disable_boot_in_binary_bytes_handles_512_byte_header(self):
        count = 10
        header_size = 512
        raw = bytearray(header_size)
        struct.pack_into("<IHH", raw, 0, bsb.MAGIC, bsb.VERSION, count)
        struct.pack_into("<I", raw, header_size - 8, bsb.BOOT_MAGIC)
        raw[header_size - 4] = 2

        patched = bsb.disable_boot_in_binary_bytes(bytes(raw))

        self.assertEqual(patched[header_size - 4], bsb.BOOT_SLOT_DISABLED)


class FirmwareMarkerTests(unittest.TestCase):
    def test_built_firmwares_embed_variant_markers_in_probe_window(self):
        probe_size = bsb.FLASH_PROBE_SIZE
        cases = (
            ("ban_1_no_wifi", b"DUCK_FW_BAN1"),
            ("ban_2_smart_wifi", b"DUCK_FW_BAN2"),
        )
        for env, marker in cases:
            path = os.path.join(ROOT_DIR, ".pio", "build", env, "firmware.bin")
            if not os.path.exists(path):
                self.skipTest(f"Missing build artifact: {path}")
            with open(path, "rb") as f:
                raw = f.read()[:probe_size]
            self.assertIn(marker, raw, f"{env} marker {marker!r} not in first {probe_size} bytes")
            self.assertEqual(bsb.detect_variant_in_bytes(raw), env)


if __name__ == "__main__":
    unittest.main()
