"""Optional camera audio; preserve video-only behavior for silent sources."""
def audio_args(enabled=True):
    if not enabled:
        return ['-an']
    # Optional mapping avoids failure if the camera has no audio stream.
    # FFmpeg uses timestamps from the same input for audio/video muxing.
    return ['-map','0:a:0?','-c:a','aac','-profile:a','aac_low','-b:a','96k','-ar','48000','-ac','2']
