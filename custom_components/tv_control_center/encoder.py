"""Reference-counted encoders shared only by identical source and audio settings."""
import asyncio
from contextlib import asynccontextmanager
import hashlib
from pathlib import Path
import tempfile
from urllib.parse import urlsplit
from .audio import audio_args


async def start_encoder(source, audio_enabled, folder):
    input_args=['-rtsp_transport','tcp'] if urlsplit(source).scheme in ('rtsp','rtsps') else []
    return await asyncio.create_subprocess_exec('ffmpeg','-nostdin','-loglevel','error',*input_args,'-i',source,'-map','0:v:0',*audio_args(audio_enabled),'-c:v','libx264','-threads','2','-preset','ultrafast','-tune','zerolatency','-profile:v','main','-pix_fmt','yuv420p','-r','24','-g','8','-keyint_min','8','-sc_threshold','0','-bf','0','-x264-params','repeat-headers=1:open-gop=0','-f','hls','-hls_time','0.333333','-hls_list_size','24','-hls_delete_threshold','16','-hls_flags','delete_segments+independent_segments+temp_file','-hls_segment_filename',str(folder/'segment_%08d.ts'),str(folder/'live.m3u8'),stdout=asyncio.subprocess.DEVNULL,stderr=asyncio.subprocess.DEVNULL)


class Encoder:
    def __init__(self, source, audio_enabled):
        self._tmp = tempfile.TemporaryDirectory(prefix='tvcc-')
        self.folder = Path(self._tmp.name)
        self.users = 0
        self.start = asyncio.create_task(start_encoder(source, audio_enabled, self.folder))

    def segments(self):
        return sorted(self.folder.glob('segment_*.ts'))

    async def close(self):
        try:
            proc = await self.start
            if proc.returncode is None:
                try:
                    proc.terminate()
                except ProcessLookupError:
                    pass
                try:
                    await asyncio.wait_for(proc.wait(),3)
                except asyncio.TimeoutError:
                    try:
                        proc.kill()
                    except ProcessLookupError:
                        pass
                    await asyncio.wait_for(proc.wait(),3)
        except (OSError, asyncio.CancelledError):
            # Startup failure has already been delivered to every waiting viewer.
            pass
        finally:
            await asyncio.to_thread(self._tmp.cleanup)


class EncoderPool:
    """One encoder per exact source/settings in this HA event loop."""

    def __init__(self):
        self._encoders = {}

    @asynccontextmanager
    async def lease(self, source, audio_enabled=True):
        # The key retains neither the URL nor credentials in clear text.
        key = (hashlib.sha256(source.encode()).digest(), bool(audio_enabled))
        encoder = self._encoders.get(key)
        if encoder is None:
            encoder = Encoder(source, audio_enabled)
            self._encoders[key] = encoder
        encoder.users += 1
        try:
            proc = await asyncio.shield(encoder.start)
            yield encoder, proc
        finally:
            encoder.users -= 1
            if not encoder.users:
                self._encoders.pop(key)
                cleanup = asyncio.create_task(encoder.close())
                try:
                    await asyncio.shield(cleanup)
                except asyncio.CancelledError:
                    await cleanup
                    raise
