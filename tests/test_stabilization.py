"""Regression tests for isolated, deterministic RC16 behavior."""
import asyncio
import importlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import AsyncMock, patch

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / 'custom_components' / 'tv_control_center'
# Isolate pure modules from Home Assistant's package initializer.
package = types.ModuleType('tvcc_test')
package.__path__ = [str(COMPONENT)]
sys.modules[package.__name__] = package
multi = importlib.import_module('tvcc_test.multi_tv')
restore = importlib.import_module('tvcc_test.restore')
errors = importlib.import_module('tvcc_test.error_reporting')
stats = importlib.import_module('tvcc_test.statistics')
dlna = importlib.import_module('tvcc_test.dlna')
ffmpeg = importlib.import_module('tvcc_test.ffmpeg_check')


class MultiTV(unittest.TestCase):
    def test_legacy_and_multiple_targets(self):
        self.assertEqual(multi.targets({'tv':'media_player.a'}), ['media_player.a'])
        self.assertEqual(multi.targets({'tvs':['media_player.a','media_player.a','camera.b','media_player.b']}),
                         ['media_player.a','media_player.b'])
        data = {'tv':'media_player.a','tv_ip':'192.168.1.1'}
        self.assertNotIn('tv_ip', multi.target_config(data, 'media_player.b'))
        data['tv_addresses']={'media_player.b':'192.168.1.2'}
        self.assertEqual(multi.target_config(data,'media_player.b')['tv_ip'],'192.168.1.2')

    def test_independent_endpoint_claims(self):
        claims = multi.EndpointClaims()
        self.assertTrue(claims.acquire('192.168.1.1'))
        self.assertTrue(claims.acquire('192.168.1.2'))
        self.assertFalse(claims.acquire('192.168.1.1'))
        claims.release('192.168.1.1')
        self.assertTrue(claims.acquire('192.168.1.1'))

    def test_partial_and_stats(self):
        rows = {'a':{'status':'completed','metrics':{'playing_seconds':3,'stop_http':200}},
                'b':{'status':'error','metrics':{'playing_seconds':5,'stop_http':500}}}
        self.assertEqual(multi.summarize(rows),'partial')
        aggregate = multi.aggregate_metrics(rows)
        self.assertEqual(aggregate['playing_seconds'],5)
        self.assertEqual(aggregate['stop_http'],500)
        counters = stats.defaults()
        stats.record(counters,'failed',aggregate,7.23)
        self.assertEqual(counters['failed'],1)
        self.assertEqual(stats.success_rate(counters),0)


class Restoration(unittest.IsolatedAsyncioTestCase):
    async def test_snapshot_and_paused_restore(self):
        soap = AsyncMock(side_effect=[
            (200,'<r><CurrentURI>http://example.test/stream</CurrentURI><CurrentURIMetaData>meta</CurrentURIMetaData></r>'),
            (200,'<r><CurrentTransportState>PAUSED_PLAYBACK</CurrentTransportState></r>'),
            (200,''),(200,''),(200,'')])
        previous = await restore.snapshot_transport(soap)
        self.assertEqual(previous,('http://example.test/stream','meta','PAUSED_PLAYBACK'))
        self.assertEqual(await restore.restore_transport(soap,previous),'restored')
        self.assertEqual([x.args[0] for x in soap.await_args_list],
                         ['GetMediaInfo','GetTransportInfo','SetAVTransportURI','Play','Pause'])

    async def test_unsupported_and_failed(self):
        soap = AsyncMock(side_effect=[(200,'<r><CurrentURI>hdmi:1</CurrentURI></r>'),
                                      (200,'<r><CurrentTransportState>PLAYING</CurrentTransportState></r>')])
        self.assertIsNone(await restore.snapshot_transport(soap))
        self.assertEqual(await restore.restore_transport(soap,None),'unsupported')
        soap = AsyncMock(return_value=(500,''))
        self.assertEqual(await restore.restore_transport(soap,('http://example.test/a','','PLAYING')),'failed')
        self.assertEqual(soap.await_count,1)

    async def test_bad_xml(self):
        self.assertIsNone(await restore.snapshot_transport(AsyncMock(return_value=(200,'<broken'))))


class Diagnostics(unittest.TestCase):
    def test_unknown_exception_is_redacted(self):
        groups = {}
        StreamError = type('StreamError',(RuntimeError,),{})
        secret = 'rtsp://user:password@192.168.1.2:554/private'
        errors.add_exception(groups,StreamError(secret),'2026.10.0',
                             {'buffer_seconds':2,'url':secret},secret)
        errors.add_exception(groups,StreamError(secret),'2026.10.0')
        result = errors.report(groups)
        self.assertNotIn(secret,json.dumps(result))
        self.assertEqual(result['errors'][0]['count'],2)
        self.assertEqual(result['errors'][0]['code'],'INTEGRATION_ERROR')

    def test_version_and_bounded_registry(self):
        self.assertEqual(errors.VERSION,json.loads((COMPONENT/'manifest.json').read_text())['version'])
        groups={}
        for i in range(120):
            errors.add(groups,'TEST_'+str(i),'test','2026.10.0')
        self.assertEqual(len(groups),100)

    def test_dlna_endpoint_is_local(self):
        xml='''<root><device><manufacturer>Example</manufacturer><serviceList><service>
        <serviceType>urn:schemas-upnp-org:service:AVTransport:2</serviceType>
        <controlURL>/control</controlURL></service></serviceList></device></root>'''
        endpoint=dlna.parse_description(xml,'http://192.168.1.2/desc','192.168.1.2')
        self.assertEqual(endpoint.url,'http://192.168.1.2/control')
        self.assertIsNone(dlna.parse_description(xml.replace('>/control<','>http://192.168.1.3/control<'),
                                                  'http://192.168.1.2/desc','192.168.1.2'))


class FFmpeg(unittest.TestCase):
    def test_missing_and_capabilities(self):
        self.assertFalse(ffmpeg.capabilities('/not/a/real/ffmpeg'))
        result=subprocess.CompletedProcess([],0,' V..... libx264 encoder\n','')
        with patch.object(ffmpeg.subprocess,'run',return_value=result):
            self.assertTrue(ffmpeg.capabilities('ffmpeg',False))
            self.assertFalse(ffmpeg.capabilities('ffmpeg',True))

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg binaries not installed')
    def test_real_encoding_with_and_without_audio(self):
        audio=importlib.import_module('tvcc_test.audio')
        self.assertTrue(ffmpeg.capabilities(shutil.which('ffmpeg')))
        for has_audio, enabled in ((True,True),(True,False),(False,True)):
            with self.subTest(has_audio=has_audio,enabled=enabled), tempfile.TemporaryDirectory() as tmp:
                output=Path(tmp)/'output.ts'
                inputs=['-f','lavfi','-i','testsrc2=size=128x96:rate=24']
                if has_audio: inputs+=['-f','lavfi','-i','sine=frequency=440:sample_rate=48000']
                subprocess.run(['ffmpeg','-hide_banner','-loglevel','error',*inputs,
                                '-t','1','-map','0:v:0',
                                # A synthetic fixture needs a separate audio input; production uses the same source.
                                *([('1:a:0?' if a=='0:a:0?' and has_audio else a) for a in audio.audio_args(enabled)]),
                                '-c:v','libx264','-threads','2','-f','mpegts',str(output)],check=True,timeout=20)
                result=subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(output)],timeout=10)
                streams=json.loads(result)['streams']
                self.assertEqual([x['codec_name'] for x in streams],['h264','aac'] if has_audio and enabled else ['h264'])


if __name__=='__main__':
    unittest.main()
