import unittest
import asyncio
from bridge import LiveWave, allowed


class Tests(unittest.IsolatedAsyncioTestCase):
    def test_isolation(self):
        self.assertTrue(allowed(["Folia.exe"], "folia.exe", False))
        for names in ([], ["other.exe"], ["folia.exe", "other.exe"], [""]):
            self.assertFalse(allowed(names, "folia.exe", False))
        self.assertFalse(allowed(["folia.exe"], "folia.exe", True))

    def test_bounded(self):
        w = LiveWave(48000)
        for _ in range(1000):
            w.push(bytes(16))
        self.assertLessEqual(w.blocks.qsize(), 100)
        w.done.set()
        self.assertEqual(w.read(512), b"")

    async def test_decoder(self):
        from pyatv.protocols.raop.audio_source import open_source
        w = LiveWave(48000)
        for _ in range(100):
            w.push(b"\x20\x10\x00\x00" * 960)
        try:
            async with asyncio.timeout(5):
                src = await open_source(w, 44100, 2, 2)
                pcm = await src.readframes(352)
                self.assertEqual(len(pcm), 352 * 4)
                self.assertTrue(any(pcm))
        finally:
            w.done.set()
            if "src" in locals():
                await src.close()
