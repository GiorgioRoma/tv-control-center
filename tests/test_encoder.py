"""One worker per identical source, independent viewer lifetimes."""
import asyncio
import importlib
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import AsyncMock, patch

package = types.ModuleType('tvcc_encoder_test')
package.__path__ = [str(Path(__file__).resolve().parents[1]/'custom_components'/'tv_control_center')]
sys.modules[package.__name__]=package
encoder=importlib.import_module('tvcc_encoder_test.encoder')


class Process:
    def __init__(self):
        self.returncode=None
        self.stops=0

    def terminate(self):
        self.stops+=1
        self.returncode=0

    async def wait(self):
        return self.returncode


class EncoderPoolTests(unittest.IsolatedAsyncioTestCase):
    async def test_shared_and_independent_lifetime(self):
        pool=encoder.EncoderPool()
        process=Process()
        with patch.object(encoder,'start_encoder',AsyncMock(return_value=process)) as start:
            async with pool.lease('rtsp://example.test/a', True) as (first,p1):
                async with pool.lease('rtsp://example.test/a', True) as (second,p2):
                    self.assertIs(first,second)
                    self.assertIs(p1,p2)
                    self.assertEqual(start.await_count,1)
                    self.assertEqual(first.users,2)
                    self.assertTrue(first.folder.exists())
                self.assertEqual(process.stops,0)
                self.assertTrue(first.folder.exists())
            self.assertEqual(process.stops,1)
            self.assertFalse(first.folder.exists())
            self.assertFalse(pool._encoders)

    async def test_distinct_source_or_audio(self):
        pool=encoder.EncoderPool()
        processes=[Process(),Process(),Process()]
        with patch.object(encoder,'start_encoder',AsyncMock(side_effect=processes)) as start:
            async with pool.lease('rtsp://example.test/a', True) as (a,_):
                async with pool.lease('rtsp://example.test/a', False) as (b,_):
                    async with pool.lease('rtsp://example.test/b', True) as (c,_):
                        self.assertEqual(len({a,b,c}),3)
            self.assertEqual(start.await_count,3)
            self.assertEqual([p.stops for p in processes],[1,1,1])

    async def test_cancel_during_shared_startup(self):
        pool=encoder.EncoderPool()
        process=Process()
        gate=asyncio.Event()
        async def launch(*args):
            await gate.wait()
            return process
        async def viewer():
            async with pool.lease('rtsp://example.test/a') as (worker,_):
                return worker
        with patch.object(encoder,'start_encoder',side_effect=launch) as start:
            first=asyncio.create_task(viewer())
            second=asyncio.create_task(viewer())
            await asyncio.sleep(0)
            first.cancel()
            await asyncio.gather(first,return_exceptions=True)
            self.assertEqual(len(pool._encoders),1)
            gate.set()
            await second
            self.assertEqual(start.call_count,1)
        self.assertEqual(process.stops,1)
        self.assertFalse(pool._encoders)

    async def test_failed_start_releases_pool(self):
        pool=encoder.EncoderPool()
        with patch.object(encoder,'start_encoder',AsyncMock(side_effect=FileNotFoundError)):
            with self.assertRaises(FileNotFoundError):
                async with pool.lease('rtsp://example.test/a'):
                    self.fail('unexpected successful start')
        self.assertFalse(pool._encoders)
