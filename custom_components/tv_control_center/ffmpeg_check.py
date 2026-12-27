"""Bounded read-only probe of required FFmpeg capabilities."""
import subprocess

def capabilities(executable, audio=True):
    try:
        result = subprocess.run(
            [executable, '-hide_banner', '-encoders'],
            capture_output=True, text=True, timeout=5, check=True,
        )
        encoders = {line.split()[1] for line in result.stdout.splitlines()
                    if len(line.split()) >= 2 and len(line.split()[0]) == 6}
        return 'libx264' in encoders and (not audio or 'aac' in encoders)
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return False
