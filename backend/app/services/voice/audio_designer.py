"""
Stateside Smiles — Audio Designer (Retention & Energy Engine)

Eliminates sterile TTS silence by:
1. Trimming leading/trailing TTS silence and tightening vocal cadence (0ms dead air)
2. Synthesizing copyright-free comedic SFX (Frame-0 hook pop, scene whooshes, punchline boom)
3. Synthesizing an upbeat lo-fi/pizzicato comedy backing groove ducked under voice (-20 dB)
4. Mixing audio cleanly via FFmpeg with `-c:v copy` (zero video quality loss, <1s runtime)
"""

import logging
import math
import os
import shutil
import subprocess
import uuid
import wave
from pathlib import Path
from typing import Optional

import numpy as np

from app.core.config import settings

logger = logging.getLogger(__name__)

SAMPLE_RATE = 44100


def _get_ffmpeg_exe() -> str:
    """Locate FFmpeg executable reliably across environments."""
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and os.path.exists(exe):
            return exe
    except Exception:
        pass
    sys_ffmpeg = shutil.which("ffmpeg")
    if sys_ffmpeg:
        return sys_ffmpeg
    for fb in (r"C:\ffmpeg\bin\ffmpeg.exe", "/usr/bin/ffmpeg", "/usr/local/bin/ffmpeg"):
        if os.path.exists(fb):
            return fb
    return "ffmpeg"


def _write_mono_wav(path: Path, samples: np.ndarray, sample_rate: int = SAMPLE_RATE) -> None:
    """Write float32 [-1, 1] numpy mono samples to 16-bit PCM WAV."""
    clipped = np.clip(samples, -0.98, 0.98)
    pcm = (clipped * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())


class AudioDesigner:
    """Procedural SFX, upbeat background music, and vocal pacing polish."""

    def __init__(self):
        self.temp_dir = Path(settings.generated_dir) / "temp" / "audio_fx"
        self.temp_dir.mkdir(parents=True, exist_ok=True)
        self.ffmpeg_exe = _get_ffmpeg_exe()

    def trim_silence_and_pace(self, audio_path: str, speed_factor: float = 1.08) -> str:
        """Strip leading/trailing TTS dead air and slightly accelerate cadence.

        Ensures Frame 0 starts speaking immediately (no 300ms swipe-window gap)
        and scene transitions flow seamlessly without awkward pauses.
        """
        if not audio_path or not os.path.exists(audio_path):
            return audio_path

        try:
            ext = Path(audio_path).suffix or ".mp3"
            out_path = str(self.temp_dir / f"tight_{uuid.uuid4().hex}{ext}")
            speed = max(0.85, min(1.25, float(speed_factor)))

            # Trim leading silence (-40dB) and trailing silence (reverse -> trim -> reverse),
            # then apply subtle atempo pace boost for punchy Shorts energy.
            af_chain = (
                "silenceremove=start_periods=1:start_duration=0:start_threshold=-40dB,"
                "areverse,"
                "silenceremove=start_periods=1:start_duration=0:start_threshold=-40dB,"
                "areverse"
            )
            if abs(speed - 1.0) > 0.01:
                af_chain += f",atempo={speed:.2f}"

            cmd = [
                self.ffmpeg_exe, "-y",
                "-i", audio_path,
                "-af", af_chain,
                out_path,
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
            if res.returncode == 0 and os.path.exists(out_path) and os.path.getsize(out_path) > 400:
                shutil.move(out_path, audio_path)
                logger.debug(f"🎙️ Trimmed silence & tightened cadence ({speed:.2f}x): {audio_path}")
        except Exception as e:
            logger.debug(f"Silence trim skipped for {audio_path}: {e}")

        return audio_path

    def generate_hook_pop_sfx(self) -> Path:
        """Crisp 0.22s bright upward pop + subtle air snap for t=0.0s scroll stop."""
        out = self.temp_dir / f"sfx_hook_{uuid.uuid4().hex}.wav"
        dur = 0.22
        t = np.linspace(0, dur, int(SAMPLE_RATE * dur), endpoint=False)
        # Rising pitch pop (380 Hz -> 980 Hz) + soft high sparkle
        freq = 380.0 + (980.0 - 380.0) * (1.0 - np.exp(-t * 22.0))
        phase = 2.0 * np.pi * np.cumsum(freq) / SAMPLE_RATE
        env = np.exp(-t * 18.0) * np.minimum(1.0, t / 0.008)
        pop = 0.45 * np.sin(phase) * env
        # Subtle soft noise breath
        rng = np.random.default_rng(42)
        air = 0.08 * rng.normal(0, 1, len(t)) * np.exp(-t * 24.0)
        _write_mono_wav(out, pop + air)
        return out

    def generate_whoosh_sfx(self) -> Path:
        """Soft 0.18s filtered air whoosh for scene transitions."""
        out = self.temp_dir / f"sfx_whoosh_{uuid.uuid4().hex}.wav"
        dur = 0.18
        t = np.linspace(0, dur, int(SAMPLE_RATE * dur), endpoint=False)
        rng = np.random.default_rng(7)
        noise = rng.normal(0, 1, len(t))
        # Simple moving-average smoothing for warm air swoosh (not harsh static)
        kernel = np.ones(18) / 18.0
        warm_noise = np.convolve(noise, kernel, mode="same")
        env = np.sin(np.pi * t / dur) ** 1.4
        _write_mono_wav(out, 0.35 * warm_noise * env)
        return out

    def generate_punchline_stinger(self) -> Path:
        """Punchy 0.35s comedic bass thump + bright chime at the payoff/twist."""
        out = self.temp_dir / f"sfx_payoff_{uuid.uuid4().hex}.wav"
        dur = 0.35
        t = np.linspace(0, dur, int(SAMPLE_RATE * dur), endpoint=False)
        # Sub-bass drop (160 Hz -> 52 Hz)
        sub_freq = 52.0 + 110.0 * np.exp(-t * 22.0)
        sub_phase = 2.0 * np.pi * np.cumsum(sub_freq) / SAMPLE_RATE
        sub = 0.55 * np.sin(sub_phase) * np.exp(-t * 9.0) * np.minimum(1.0, t / 0.006)
        # Bright chord chime accent (C6 + G6)
        chime = (
            0.16 * np.sin(2.0 * np.pi * 1046.5 * t)
            + 0.12 * np.sin(2.0 * np.pi * 1567.98 * t)
        ) * np.exp(-t * 14.0)
        _write_mono_wav(out, sub + chime)
        return out

    def generate_comedy_bgm(self, duration: float) -> Path:
        """Synthesize a clean, cheerful, copyright-free pizzicato comedy beat.

        120 BPM bouncy chord progression (C - G - Am - F style pizzicato plucks)
        with soft rhythmic pulse, engineered to sit cleanly at low volume under speech.
        """
        out = self.temp_dir / f"bgm_{uuid.uuid4().hex}.wav"
        dur = max(2.0, float(duration) + 0.5)
        total_samples = int(SAMPLE_RATE * dur)
        buf = np.zeros(total_samples, dtype=np.float32)

        beat_dur = 0.25  # 120 BPM eighth-note grid (4 notes/sec)
        # Upbeat playful progression (MIDI-like Hz frequencies)
        progression = [
            (261.63, 329.63, 392.00),  # C major
            (196.00, 293.66, 392.00),  # G major
            (220.00, 261.63, 329.63),  # A minor
            (174.61, 261.63, 349.23),  # F major
        ]
        arp_pattern = [0, 1, 2, 1, 0, 2, 1, 2]
        pluck_len = int(SAMPLE_RATE * 0.22)
        pt = np.linspace(0, 0.22, pluck_len, endpoint=False)
        pluck_env = np.exp(-pt * 14.0) * np.minimum(1.0, pt / 0.008)

        step = 0
        pos = 0
        while pos < total_samples:
            chord = progression[(step // 8) % len(progression)]
            freq = chord[arp_pattern[step % len(arp_pattern)]]
            # Warm marimba/pizzicato pluck (fundamental + gentle 2nd harmonic)
            note = (
                0.28 * np.sin(2.0 * np.pi * freq * pt)
                + 0.08 * np.sin(2.0 * np.pi * (freq * 2.0) * pt)
            ) * pluck_env

            # Soft bass thump on downbeats (every 2 beats)
            if step % 2 == 0:
                bass_freq = chord[0] * 0.5
                note += 0.22 * np.sin(2.0 * np.pi * bass_freq * pt) * np.exp(-pt * 11.0)

            end_idx = min(total_samples, pos + pluck_len)
            buf[pos:end_idx] += note[:end_idx - pos]
            step += 1
            pos = int(step * beat_dur * SAMPLE_RATE)

        _write_mono_wav(out, buf)
        return out

    def enhance_video_audio(
        self,
        video_path: str,
        scene_durations: list[float],
        is_shorts: bool = True,
    ) -> bool:
        """Mix upbeat ducked BGM and timed comedic SFX onto a rendered MP4 using `-c:v copy`.

        Returns True if enhanced cleanly; never destroys the original video on failure.
        """
        if not video_path or not os.path.exists(video_path):
            return False

        total_dur = sum(d for d in scene_durations if d and d > 0)
        if total_dur < 1.5:
            return False

        temp_files: list[Path] = []
        try:
            bgm_wav = self.generate_comedy_bgm(total_dur)
            hook_sfx = self.generate_hook_pop_sfx()
            whoosh_sfx = self.generate_whoosh_sfx()
            payoff_sfx = self.generate_punchline_stinger()
            temp_files.extend([bgm_wav, hook_sfx, whoosh_sfx, payoff_sfx])

            inputs = ["-i", video_path, "-i", str(bgm_wav), "-i", str(hook_sfx)]
            filter_parts = [
                # Normalize & preserve primary narration voice cleanly
                "[0:a]volume=1.15[voice]",
                # Subtle background comedy beat (low enough so voice is crystal clear)
                f"[1:a]volume={'0.13' if is_shorts else '0.09'},atrim=0:{total_dur:.2f}[bgm]",
                # Frame-0 scroll-stopper pop right at t=0.0s
                "[2:a]volume=0.40[sfx0]",
            ]
            mix_labels = ["[voice]", "[bgm]", "[sfx0]"]
            next_idx = 3

            # Compute scene cut timestamps
            elapsed = 0.0
            num_scenes = len(scene_durations)
            for idx, dur in enumerate(scene_durations[:-1]):
                elapsed += dur
                delay_ms = int(elapsed * 1000)
                if idx == num_scenes - 2:
                    # Final transition into payoff/punchline gets comedic stinger
                    inputs.extend(["-i", str(payoff_sfx)])
                    filter_parts.append(
                        f"[{next_idx}:a]adelay={delay_ms}|{delay_ms},volume=0.45[sfx{next_idx}]"
                    )
                else:
                    inputs.extend(["-i", str(whoosh_sfx)])
                    filter_parts.append(
                        f"[{next_idx}:a]adelay={delay_ms}|{delay_ms},volume=0.32[sfx{next_idx}]"
                    )
                mix_labels.append(f"[sfx{next_idx}]")
                next_idx += 1

            mix_inputs = "".join(mix_labels)
            filter_parts.append(
                f"{mix_inputs}amix=inputs={len(mix_labels)}:duration=first:normalize=0,"
                f"alimiter=limit=0.95[aout]"
            )
            filter_str = ";".join(filter_parts)

            out_path = str(Path(video_path).with_suffix("")) + "_audiofx.mp4"
            cmd = [
                self.ffmpeg_exe, "-y",
                *inputs,
                "-filter_complex", filter_str,
                "-map", "0:v",
                "-map", "[aout]",
                "-c:v", "copy",
                "-c:a", "aac",
                "-b:a", "192k",
                "-shortest",
                out_path,
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            if res.returncode == 0 and os.path.exists(out_path) and os.path.getsize(out_path) > 10000:
                shutil.move(out_path, video_path)
                logger.info(
                    f"🎵 Enhanced video audio (BGM + {next_idx - 2} SFX hits) in single copy pass: {video_path}"
                )
                return True

            logger.warning(f"AudioDesigner FFmpeg mix skipped: {res.stderr[:250]}")
            return False

        except Exception as e:
            logger.warning(f"AudioDesigner enhancement skipped: {e}")
            return False
        finally:
            for tf in temp_files:
                try:
                    if tf.exists():
                        tf.unlink()
                except Exception:
                    pass
