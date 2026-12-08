"""
Stateside Smiles — Video Compositor (2026 Algorithm Optimized)

Assembles the final video from scene videos, narration audio,
burned-in kinetic captions, text overlay hooks, and transitions
using MoviePy and FFmpeg.

2026 ALGORITHM OPTIMIZATION:
- ZERO intro/outro — every second is content (retention killer eliminated)
- Burned-in kinetic captions — 79% of top Shorts use them (muted viewers stay)
- Text overlay hooks between scenes — "Wait for it..." pattern interrupts
- Seamless loop-friendly assembly — end flows into beginning for re-watches
- 60fps rendering for smoother mobile playback
- Whip-pan transitions between scenes for pacing energy
"""

import logging
import math
import os
import uuid
from pathlib import Path
from typing import Optional

from moviepy import (
    AudioFileClip,
    ColorClip,
    CompositeVideoClip,
    ImageClip,
    TextClip,
    VideoFileClip,
    concatenate_videoclips,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import async_session_factory
from app.models.scene import Scene
from app.models.script import Script
from app.models.video import Video
from app.services.editor.assets import (
    CAPTION_CONFIG,
    COLORS,
    FONTS,
    FONT_SIZES,
    HOOK_FRAME_CONFIG,
    INTRO_DURATION,
    OUTRO_DURATION,
    SERIES_PILL_CONFIG,
    SUBSCRIBE_OVERLAY_CONFIG,
    TEXT_OVERLAY_CONFIG,
    TRANSITIONS,
    VIDEO_CONFIG,
    LOWER_THIRD,
)
from app.services.editor.subtitler import generate_subtitles

logger = logging.getLogger(__name__)


class VideoCompositor:
    """Assembles the final video from scene assets — 2026 algorithm optimized."""

    def __init__(self, video_format: str = None):
        self.output_dir = Path(settings.generated_dir) / "videos"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.temp_dir = Path(settings.generated_dir) / "temp"
        self.temp_dir.mkdir(parents=True, exist_ok=True)
        self.video_format = video_format or getattr(settings, "video_format", "shorts")
        if self.video_format == "regular":
            self.width = getattr(settings, "regular_video_width", 1920)
            self.height = getattr(settings, "regular_video_height", 1080)
            self.fps = 30
        else:
            self.width = VIDEO_CONFIG["width"]
            self.height = VIDEO_CONFIG["height"]
            self.fps = VIDEO_CONFIG["fps"]
        self.content_mode = getattr(settings, "content_mode", "entertainment")

    def _get_font(self, size: int, bold: bool = True):
        """Get best available system font for Pillow rendering."""
        from PIL import ImageFont
        font_names = [
            "arialbd.ttf" if bold else "arial.ttf",
            "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "C:\\Windows\\Fonts\\arialbd.ttf" if bold else "C:\\Windows\\Fonts\\arial.ttf",
            "C:\\Windows\\Fonts\\segoeuib.ttf" if bold else "C:\\Windows\\Fonts\\segoeui.ttf",
        ]
        for name in font_names:
            try:
                return ImageFont.truetype(name, size)
            except (OSError, IOError):
                continue
        try:
            return ImageFont.load_default()
        except Exception:
            return None

    def _wrap_text(self, text: str, max_chars: int = 40) -> list[str]:
        """Wrap text into readable lines."""
        import textwrap
        lines = textwrap.wrap(text, width=max_chars)
        return lines if lines else [text]

    def create_scene_clip(
        self,
        video_path: Optional[str] = None,
        image_path: Optional[str] = None,
        audio_path: str = "",
        title: str = "",
        source_text: str = "",
        order: int = 1,
        text_overlay: str = "",
    ) -> CompositeVideoClip:
        """Create a single scene clip with dynamic moving video, audio,
        burned-in captions, and text overlay hooks for vertical 9:16 video.

        2026 optimization: No lower-third branding (wastes attention),
        added text overlay hooks for mid-video retention.
        """
        layers = []

        # Determine duration from audio first (keep handle reference to close cleanly)
        duration = 3.0
        loaded_audio = None
        if audio_path and os.path.exists(audio_path):
            try:
                loaded_audio = AudioFileClip(audio_path)
                duration = max(0.8, loaded_audio.duration + 0.1)  # Tight trim — no dead air padding
            except Exception as e:
                logger.warning(f"Could not load audio duration for {audio_path}: {e}")

        # 1. Primary Dynamic Moving Video Layer
        video_loaded = False
        if video_path and os.path.exists(video_path) and os.path.getsize(video_path) > 1000:
            try:
                vid_clip = VideoFileClip(video_path)
                vid_clip = vid_clip.resized((self.width, self.height))
                if vid_clip.duration < duration:
                    try:
                        from moviepy.video.fx import Loop
                        vid_clip = vid_clip.with_effects([Loop(duration=duration)])
                    except Exception:
                        vid_clip = vid_clip.with_duration(duration)
                else:
                    vid_clip = vid_clip.with_duration(duration)
                layers.append(vid_clip)
                video_loaded = True
                logger.info(f"🎬 Scene {order} using dynamic video clip: {video_path}")
            except Exception as e:
                logger.warning(f"Could not load video clip {video_path}: {e}")

        # 2. Dynamic Motion Synthesis fallback (synthesizes motion video from image)
        if not video_loaded:
            try:
                from app.services.visuals.video_generator import VideoGenerator
                vgen = VideoGenerator()
                target_img = image_path if (image_path and os.path.exists(image_path) and os.path.getsize(image_path) > 1000) else None
                if not target_img:
                    target_img = vgen.image_gen._generate_editorial_graphic_card(title or source_text)

                motion_vid_path = vgen._synthesize_motion_video(
                    image_path=target_img,
                    duration=duration,
                    width=self.width,
                    height=self.height,
                )
                if motion_vid_path and os.path.exists(motion_vid_path):
                    vid_clip = VideoFileClip(motion_vid_path).with_duration(duration)
                    layers.append(vid_clip)
                    video_loaded = True
                    logger.info(f"🎥 Scene {order} motion video synthesized from {target_img}")
            except Exception as e:
                logger.warning(f"Motion video synthesis in compositor failed: {e}")

        # 3. Ultimate Fallback: Static Image Clip
        if not video_loaded:
            if image_path and os.path.exists(image_path) and os.path.getsize(image_path) > 1000:
                try:
                    img_clip = (
                        ImageClip(image_path)
                        .resized((self.width, self.height))
                        .with_duration(duration)
                    )
                    layers.append(img_clip)
                except Exception as e:
                    logger.warning(f"Could not load image {image_path}: {e}")
                    fallback_card = self._create_scene_fallback_card(title or source_text, duration)
                    layers.append(fallback_card)
            else:
                fallback_card = self._create_scene_fallback_card(title or source_text, duration)
                layers.append(fallback_card)

        # Text overlay hook — pattern interrupts that prevent swiping
        # Scene 1 gets a larger, bolder "hook frame" overlay at t=0 to stop the scroll
        if text_overlay and text_overlay.strip():
            if order == 1:
                # Scene 1: Large bold hook frame overlay visible at thumbnail size
                hook_frame = self._create_hook_frame_overlay(text_overlay, duration)
                if hook_frame:
                    layers.append(hook_frame)
            else:
                overlay_clip = self._create_text_overlay_hook(text_overlay, duration)
                if overlay_clip:
                    layers.append(overlay_clip)

        # Burned-in kinetic captions from the scene narration text
        # 79% of top Shorts use on-screen captions — timed chunks ensure ALL spoken
        # words appear dynamically (no truncation past word 8)
        if source_text and source_text.strip():
            caption_clips = self._create_burned_in_caption_clips(source_text, duration)
            layers.extend(caption_clips)

        # Compose clip
        scene_clip = CompositeVideoClip(layers, size=(self.width, self.height)).with_duration(duration)

        # Attach audio (reuse already-opened clip handle)
        if loaded_audio is not None:
            try:
                scene_clip = scene_clip.with_audio(loaded_audio)
            except Exception as e:
                logger.warning(f"Could not attach audio to scene: {e}")

        return scene_clip

    def _create_burned_in_caption(self, text: str, duration: float) -> Optional[ImageClip]:
        """Single-clip caption helper (kept for backwards compatibility)."""
        clips = self._create_burned_in_caption_clips(text, duration)
        return clips[0] if clips else None

    def _create_burned_in_caption_clips(self, text: str, duration: float) -> list[ImageClip]:
        """Create timed kinetic caption clips covering 100% of the scene narration.

        Splits narration into punchy 2-3 word bursts timed proportionally by
        character length across the audio duration, highlighting the final/emphasis
        word in gold (#FFD700) for higher silent-viewer retention.
        """
        from PIL import Image, ImageDraw

        clean_text = text.strip()
        if not clean_text:
            return []

        words = clean_text.split()
        max_words = CAPTION_CONFIG.get("max_words_per_line", 3)
        chunks = [
            " ".join(words[i:i + max_words])
            for i in range(0, len(words), max_words)
        ]
        if not chunks:
            return []

        is_wide = self.width > self.height
        font_sz = CAPTION_CONFIG.get("font_size", 68)
        if is_wide:
            font_sz = max(54, int(font_sz * 0.9))
        font = self._get_font(font_sz, bold=True)
        stroke_w = CAPTION_CONFIG.get("stroke_width", 5)
        shadow_offset = CAPTION_CONFIG.get("shadow_offset", 3)
        pos_y = (self.height - 220) if is_wide else (CAPTION_CONFIG.get("position_y", 940) - 80)

        # Distribute timing proportionally by character count so fast words don't linger
        weights = [max(4, len(c)) for c in chunks]
        total_weight = sum(weights)
        caption_clips: list[ImageClip] = []
        current_start = 0.0

        for idx, chunk in enumerate(chunks):
            chunk_dur = duration * (weights[idx] / total_weight)
            if idx == len(chunks) - 1:
                chunk_dur = max(0.15, duration - current_start)

            chunk_words = chunk.split()
            line_h = font_sz + 24
            img_h = line_h + 24
            caption_img = Image.new("RGBA", (self.width, img_h), (0, 0, 0, 0))
            draw = ImageDraw.Draw(caption_img)

            # Measure total line width so we can color-highlight the emphasis word
            word_widths = []
            space_w = 18
            try:
                sb = draw.textbbox((0, 0), " ", font=font)
                space_w = max(10, sb[2] - sb[0])
                for w in chunk_words:
                    wb = draw.textbbox((0, 0), w, font=font)
                    word_widths.append(wb[2] - wb[0])
            except Exception:
                word_widths = [len(w) * (font_sz // 2) for w in chunk_words]

            total_w = sum(word_widths) + space_w * max(0, len(chunk_words) - 1)
            cur_x = (self.width - total_w) // 2
            y_pos = 12

            for w_idx, w in enumerate(chunk_words):
                # Highlight the punch/last word of the burst in gold
                is_emphasis = (len(chunk_words) > 1 and w_idx == len(chunk_words) - 1) or w.isupper()
                fill_col = (255, 215, 0, 255) if is_emphasis else (255, 255, 255, 255)

                draw.text(
                    (cur_x + shadow_offset, y_pos + shadow_offset),
                    w, font=font, fill=(0, 0, 0, 210), anchor="lt",
                )
                draw.text(
                    (cur_x, y_pos),
                    w, font=font, fill=fill_col, anchor="lt",
                    stroke_width=stroke_w, stroke_fill=(0, 0, 0, 255),
                )
                cur_x += word_widths[w_idx] + space_w

            caption_path = self.temp_dir / f"cap_{uuid.uuid4().hex}.png"
            caption_img.save(str(caption_path), "PNG")

            clip = (
                ImageClip(str(caption_path))
                .with_position(("center", pos_y))
                .with_start(current_start)
                .with_duration(chunk_dur)
            )
            caption_clips.append(clip)
            current_start += chunk_dur

        return caption_clips

    def _create_text_overlay_hook(self, text: str, scene_duration: float) -> Optional[ImageClip]:
        """Create a text overlay hook ("Wait for it...", "Nobody talks about this...").

        These are proven retention pattern interrupts — they appear briefly
        during a scene transition to keep the viewer watching.
        """
        from PIL import Image, ImageDraw

        clean_text = text.strip()
        if not clean_text:
            return None

        font = self._get_font(TEXT_OVERLAY_CONFIG.get("font_size", 48), bold=True)
        pad_x = TEXT_OVERLAY_CONFIG.get("padding_x", 32)
        pad_y = TEXT_OVERLAY_CONFIG.get("padding_y", 16)

        # Measure text size
        dummy_img = Image.new("RGBA", (1, 1))
        dummy_draw = ImageDraw.Draw(dummy_img)
        try:
            bbox = dummy_draw.textbbox((0, 0), clean_text, font=font)
            text_w = bbox[2] - bbox[0]
            text_h = bbox[3] - bbox[1]
        except Exception:
            text_w, text_h = 400, 50

        # Create pill-shaped overlay
        overlay_w = text_w + pad_x * 2
        overlay_h = text_h + pad_y * 2
        overlay_w = min(overlay_w, self.width - 80)  # Keep within screen

        overlay_img = Image.new("RGBA", (overlay_w, overlay_h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay_img)

        # Rounded rectangle background
        border_radius = TEXT_OVERLAY_CONFIG.get("border_radius", 16)
        draw.rounded_rectangle(
            [(0, 0), (overlay_w, overlay_h)],
            radius=border_radius,
            fill=(0, 0, 0, 180),  # Semi-transparent black
        )

        # Text
        draw.text(
            (overlay_w // 2, overlay_h // 2),
            clean_text,
            font=font,
            fill=(255, 255, 255, 255),
            anchor="mm",
        )

        overlay_path = self.temp_dir / f"hook_{uuid.uuid4().hex}.png"
        overlay_img.save(str(overlay_path), "PNG")

        pos_y = TEXT_OVERLAY_CONFIG.get("position_y", 480)
        show_duration = TEXT_OVERLAY_CONFIG.get("duration", 2.0)

        # Show in the first half of the scene (when the viewer is most likely to swipe)
        start_time = min(1.0, scene_duration * 0.1)

        return (
            ImageClip(str(overlay_path))
            .with_position(("center", pos_y))
            .with_start(start_time)
            .with_duration(min(show_duration, scene_duration - start_time))
        )

    def _create_hook_frame_overlay(self, text: str, scene_duration: float) -> Optional[ImageClip]:
        """Create a large, bold scroll-stopper text overlay for Scene 1.

        This appears at t=0 (frame 0) with a vivid red background,
        designed to be visible even at thumbnail size in the Shorts feed.
        The goal is to stop the viewer's scroll before their thumb
        completes the swipe gesture (~0.3s decision window).
        """
        from PIL import Image, ImageDraw

        clean_text = text.strip()
        if not clean_text:
            return None

        config = HOOK_FRAME_CONFIG
        font = self._get_font(config.get("font_size", 80), bold=True)
        pad_x = config.get("padding_x", 40)
        pad_y = config.get("padding_y", 20)

        # Measure text size
        dummy_img = Image.new("RGBA", (1, 1))
        dummy_draw = ImageDraw.Draw(dummy_img)
        try:
            # Word-wrap if text is too wide
            import textwrap
            max_chars = 18  # Short lines for large font
            wrapped_lines = textwrap.wrap(clean_text, width=max_chars)
            if not wrapped_lines:
                wrapped_lines = [clean_text]

            line_height = config.get("font_size", 80) + 10
            max_line_w = 0
            for line in wrapped_lines:
                bbox = dummy_draw.textbbox((0, 0), line, font=font)
                line_w = bbox[2] - bbox[0]
                max_line_w = max(max_line_w, line_w)
            text_h = line_height * len(wrapped_lines)
        except Exception:
            max_line_w, text_h = 500, 90
            wrapped_lines = [clean_text]

        # Create pill-shaped overlay
        overlay_w = max_line_w + pad_x * 2
        overlay_h = text_h + pad_y * 2
        overlay_w = min(overlay_w, self.width - 60)

        overlay_img = Image.new("RGBA", (overlay_w, overlay_h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay_img)

        # Parse bg color & optional border color
        bg_hex = config.get("bg_color", "#111827EB")
        bg_rgb = self._hex_to_rgb(bg_hex[:7])
        bg_alpha = int(bg_hex[7:9], 16) if len(bg_hex) > 7 else 235

        border_hex = config.get("border_color", "#FFD700FF")
        border_rgb = self._hex_to_rgb(border_hex[:7])
        border_alpha = int(border_hex[7:9], 16) if len(border_hex) > 7 else 255

        font_hex = config.get("font_color", "#FFD700")
        font_rgb = self._hex_to_rgb(font_hex[:7])

        border_radius = config.get("border_radius", 20)
        draw.rounded_rectangle(
            [(0, 0), (overlay_w, overlay_h)],
            radius=border_radius,
            fill=(*bg_rgb, bg_alpha),
            outline=(*border_rgb, border_alpha),
            width=4,
        )

        # Render each line centered
        for i, line in enumerate(wrapped_lines):
            y_pos = pad_y + i * line_height
            draw.text(
                (overlay_w // 2, y_pos + line_height // 2),
                line,
                font=font,
                fill=(*font_rgb, 255),
                anchor="mm",
                stroke_width=3,
                stroke_fill=(0, 0, 0, 220),
            )

        overlay_path = self.temp_dir / f"hook_frame_{uuid.uuid4().hex}.png"
        overlay_img.save(str(overlay_path), "PNG")

        pos_y = (140 if self.width > self.height else config.get("position_y", 260))
        hook_duration = config.get("duration", 1.6)
        start_time = config.get("start_time", 0.0)

        return (
            ImageClip(str(overlay_path))
            .with_position(("center", pos_y))
            .with_start(start_time)
            .with_duration(min(hook_duration, scene_duration))
        )

    def _create_subscribe_overlay(self, total_duration: float, series_name: str = None) -> Optional[ImageClip]:
        """Create a subscribe CTA banner placed at mid-video for maximum visibility.

        Moved from end-of-video to mid-video (50% of duration) because Shorts
        viewers have a 20-37% 'Stayed to Watch' rate — most swipe before the end.
        Mid-video placement ensures the CTA is actually seen.

        Args:
            total_duration: Total video duration in seconds
            series_name: Optional series name for series-aware CTA text
        """
        from PIL import Image, ImageDraw

        config = SUBSCRIBE_OVERLAY_CONFIG
        cta_duration = config.get("duration", 1.8)

        if total_duration < cta_duration + 2.0:
            return None  # Video too short for CTA

        # Series-aware CTA text
        if series_name and series_name != "Stateside Smiles":
            cta_text = f"😂 Subscribe for daily {series_name}! 👇"
        else:
            cta_text = config.get("text", "😂 Subscribe to Stateside Smiles! 👇")

        font = self._get_font(config.get("font_size", 36), bold=True)
        pad_x = config.get("padding_x", 36)
        pad_y = config.get("padding_y", 14)

        # Measure text
        dummy_img = Image.new("RGBA", (1, 1))
        dummy_draw = ImageDraw.Draw(dummy_img)
        try:
            bbox = dummy_draw.textbbox((0, 0), cta_text, font=font)
            text_w = bbox[2] - bbox[0]
            text_h = bbox[3] - bbox[1]
        except Exception:
            text_w, text_h = 500, 40

        overlay_w = text_w + pad_x * 2
        overlay_h = text_h + pad_y * 2
        overlay_w = min(overlay_w, self.width - 60)

        overlay_img = Image.new("RGBA", (overlay_w, overlay_h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay_img)

        # Parse bg color
        bg_hex = config.get("bg_color", "#EC4899EE")
        bg_rgb = self._hex_to_rgb(bg_hex[:7])
        bg_alpha = int(bg_hex[7:9], 16) if len(bg_hex) > 7 else 235

        border_radius = config.get("border_radius", 22)
        draw.rounded_rectangle(
            [(0, 0), (overlay_w, overlay_h)],
            radius=border_radius,
            fill=(*bg_rgb, bg_alpha),
            outline=(255, 255, 255, 220),
            width=3,
        )
        draw.text(
            (overlay_w // 2, overlay_h // 2),
            cta_text,
            font=font,
            fill=(255, 255, 255, 255),
            anchor="mm",
        )

        overlay_path = self.temp_dir / f"subscribe_cta_{uuid.uuid4().hex}.png"
        overlay_img.save(str(overlay_path), "PNG")

        is_wide = self.width > self.height
        pos_y = (self.height - 150) if is_wide else (self.height - config.get("position_y_offset", 440))

        # Show at payoff/climax (default 65% of duration) in safe zone
        placement = config.get("placement", "mid_video")
        if placement == "mid_video":
            mid_ratio = config.get("mid_video_ratio", 0.65)
            start_time = max(1.5, total_duration * mid_ratio)
            if total_duration - start_time < 1.5 and total_duration > 3.0:
                start_time = max(1.0, total_duration - cta_duration)
        else:
            start_time = max(0.0, total_duration - cta_duration)

        return (
            ImageClip(str(overlay_path))
            .with_position(("center", pos_y))
            .with_start(start_time)
            .with_duration(min(cta_duration, max(0.5, total_duration - start_time)))
        )

    def _create_series_pill_overlay(self, series_name: str, series_emoji: str, total_duration: float) -> Optional[ImageClip]:
        """Create a series branding pill overlay at the top of the screen.

        Shows the recurring series name (e.g., '🏆 Petty Revenge Hall of Fame')
        for the first 4 seconds to build brand recognition and create a
        'collection' feel that encourages subscribing for more episodes.
        """
        from PIL import Image, ImageDraw

        if not series_name or series_name == "Stateside Smiles":
            return None

        config = SERIES_PILL_CONFIG
        pill_text = f"{series_emoji} {series_name}"
        pill_duration = min(config.get("duration", 4.0), total_duration - 0.5)

        if pill_duration < 1.0:
            return None

        font = self._get_font(config.get("font_size", 28), bold=True)
        pad_x = config.get("padding_x", 24)
        pad_y = config.get("padding_y", 10)

        # Measure text
        dummy_img = Image.new("RGBA", (1, 1))
        dummy_draw = ImageDraw.Draw(dummy_img)
        try:
            bbox = dummy_draw.textbbox((0, 0), pill_text, font=font)
            text_w = bbox[2] - bbox[0]
            text_h = bbox[3] - bbox[1]
        except Exception:
            text_w, text_h = 400, 30

        overlay_w = text_w + pad_x * 2
        overlay_h = text_h + pad_y * 2
        overlay_w = min(overlay_w, self.width - 80)

        overlay_img = Image.new("RGBA", (overlay_w, overlay_h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay_img)

        # Parse bg color (purple semi-transparent)
        bg_hex = config.get("bg_color", "#7C3AEDDD")
        bg_rgb = self._hex_to_rgb(bg_hex[:7])
        bg_alpha = int(bg_hex[7:9], 16) if len(bg_hex) > 7 else 220

        border_radius = config.get("border_radius", 16)
        draw.rounded_rectangle(
            [(0, 0), (overlay_w, overlay_h)],
            radius=border_radius,
            fill=(*bg_rgb, bg_alpha),
        )
        draw.text(
            (overlay_w // 2, overlay_h // 2),
            pill_text,
            font=font,
            fill=(255, 255, 255, 255),
            anchor="mm",
        )

        overlay_path = self.temp_dir / f"series_pill_{uuid.uuid4().hex}.png"
        overlay_img.save(str(overlay_path), "PNG")

        pos_y = 36 if (self.width > self.height) else config.get("position_y", 110)

        return (
            ImageClip(str(overlay_path))
            .with_position(("center", pos_y))
            .with_start(0.3)  # Slight delay after video start
            .with_duration(pill_duration)
        )

    def _create_scene_fallback_card(self, title: str, duration: float) -> ImageClip:
        """Create a high-contrast editorial news graphic card for vertical 9:16 screen when no image is available."""
        from PIL import Image, ImageDraw

        img = Image.new("RGB", (self.width, self.height), color=(10, 22, 40))
        draw = ImageDraw.Draw(img)

        # Deep news gradient
        for y in range(self.height):
            ratio = y / self.height
            r = int(10 + ratio * 15)
            g = int(22 + ratio * 25)
            b = int(40 + ratio * 35)
            draw.line([(0, y), (self.width, y)], fill=(r, g, b))

        # Central editorial card container (Vertical proportions)
        card_x1, card_y1 = 60, 300
        card_x2, card_y2 = self.width - 60, self.height - 450
        draw.rounded_rectangle(
            [(card_x1, card_y1), (card_x2, card_y2)],
            radius=24,
            fill=(15, 30, 55, 230),
            outline=(0, 180, 216),
            width=3,
        )

        # Accent top bar on card
        draw.rectangle([(card_x1, card_y1), (card_x2, card_y1 + 12)], fill=(0, 229, 255))

        # Card header badge
        font_badge = self._get_font(28, bold=True)
        badge_color = (245, 158, 11) if self.content_mode == "entertainment" else (0, 180, 216)
        draw.rounded_rectangle([(card_x1 + 40, card_y1 + 45), (card_x1 + 320, card_y1 + 100)], radius=12, fill=badge_color)
        badge_text = "STATESIDE SMILES" if self.content_mode == "entertainment" else "NEWS COVERAGE"
        draw.text((card_x1 + 60, card_y1 + 58), badge_text, font=font_badge, fill=(255, 255, 255))

        # Topic Title
        fallback_title = "Stateside Smiles Comedy" if self.content_mode == "entertainment" else "Global News Update"
        clean_title = title.strip() or fallback_title
        font_title = self._get_font(48, bold=True)
        lines = self._wrap_text(clean_title, max_chars=26)[:4]
        for idx, line in enumerate(lines):
            draw.text((card_x1 + 40, card_y1 + 150 + idx * 70), line, font=font_title, fill=(255, 255, 255))

        # Decorative visual audio waves
        wave_y = card_y2 - 80
        for x_step in range(card_x1 + 40, card_x2 - 40, 14):
            bar_h = int(20 + 30 * math.sin((x_step - card_x1) * 0.05))
            draw.line([(x_step, wave_y - bar_h), (x_step, wave_y + bar_h)], fill=(0, 229, 255), width=5)

        card_path = self.temp_dir / f"card_{uuid.uuid4().hex}.png"
        img.save(str(card_path), "PNG")

        return ImageClip(str(card_path)).with_duration(duration)

    def render_video(
        self,
        clips: list,
        output_name: str = None,
        overlays: list = None,
    ) -> str:
        """Render the final video from a list of clips and optional top-level overlays in one pass."""
        output_name = output_name or f"video_{uuid.uuid4().hex}"
        output_path = self.output_dir / f"{output_name}.mp4"

        logger.info(f"🎬 Rendering video with {len(clips)} clips...")

        # Concatenate all clips
        base = concatenate_videoclips(clips, method="compose")
        if overlays:
            final = CompositeVideoClip([base, *overlays], size=(self.width, self.height))
        else:
            final = base

        # Render
        final.write_videofile(
            str(output_path),
            fps=self.fps,
            codec=VIDEO_CONFIG["codec"],
            audio_codec=VIDEO_CONFIG["audio_codec"],
            audio_bitrate=VIDEO_CONFIG["audio_bitrate"],
            bitrate=VIDEO_CONFIG["video_bitrate"],
            preset=VIDEO_CONFIG["preset"],
            threads=4,
            logger=None,
        )

        # Cleanup
        final.close()
        if overlays:
            try:
                base.close()
            except Exception:
                pass
            for ov in overlays:
                try:
                    ov.close()
                except Exception:
                    pass
        for clip in clips:
            try:
                clip.close()
            except Exception:
                pass

        file_size = output_path.stat().st_size
        logger.info(
            f"✅ Video rendered: {output_path} "
            f"({file_size / 1024 / 1024:.1f} MB)"
        )

        return str(output_path)

    def _hex_to_rgb(self, hex_color: str) -> tuple:
        """Convert hex color to RGB tuple."""
        hex_color = hex_color.lstrip("#")
        if len(hex_color) > 6:
            hex_color = hex_color[:6]  # Strip alpha
        return tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))


async def compose_video(script_id: int) -> int:
    """
    Main video composition entry point called by Celery task.
    Assembles all scene assets into a final video.

    2026 Algorithm Optimization:
    - NO intro clip — jump straight into the hook scene
    - NO outro clip — video ends with loop-bridge that flows back to start
    - Burned-in captions on every scene
    - Text overlay hooks between scenes for retention
    - Seamless assembly for re-watch looping

    Returns the video ID.
    """
    async with async_session_factory() as db:
        # Fetch script
        script = await db.get(Script, script_id)
        if not script:
            raise ValueError(f"Script {script_id} not found")

        video_format = getattr(script, "video_format", "") or getattr(settings, "video_format", "shorts")
        compositor = VideoCompositor(video_format=video_format)

        # Fetch scenes
        result = await db.execute(
            select(Scene)
            .where(Scene.script_id == script_id)
            .order_by(Scene.order)
        )
        scenes = result.scalars().all()

        if not scenes:
            raise ValueError(f"No scenes found for script {script_id}")

        logger.info(
            f"🎬 Composing video for script '{script.title}' "
            f"({len(scenes)} scenes) — NO intro/outro, loop-optimized"
        )

        # Parse content_json upfront so we recover text_overlay & series_info reliably
        import json as _json
        import re as _re
        script_data = {}
        try:
            content_json = getattr(script, "content_json", None) or "{}"
            if isinstance(content_json, str):
                script_data = _json.loads(content_json)
        except Exception:
            script_data = {}

        json_scenes_by_order = {}
        for idx, sc_json in enumerate(script_data.get("scenes", []) or []):
            if isinstance(sc_json, dict):
                json_scenes_by_order[sc_json.get("order", idx + 1)] = sc_json

        # Build clip list — NO intro, NO outro, just pure content
        clips = []

        for scene in scenes:
            # In 2026 loop architecture, there is no CTA scene.
            # But handle legacy scripts that might still have one.
            if scene.scene_type == "cta":
                continue

            scene_title = scene.title if scene.title and scene.title.strip() else script.title

            # Resolve text_overlay: Scene column -> script.content_json -> Scene 1 distinct hook
            text_overlay = (getattr(scene, "text_overlay", None) or "").strip()
            if not text_overlay:
                json_sc = json_scenes_by_order.get(scene.order) or {}
                text_overlay = (json_sc.get("text_overlay") or "").strip()
            if not text_overlay and scene.order == 1:
                # Synthesize a distinct curiosity hook (NEVER duplicate spoken captions!)
                title_lower = (script.title or "").lower()
                if any(w in title_lower for w in ["revenge", "karma", "towed", "boss", "fired", "petty"]):
                    text_overlay = "INSTANT KARMA 💀"
                elif any(w in title_lower for w in ["wrong", "villain", "aita", "neighbor"]):
                    text_overlay = "WHO IS WRONG?! ⚖️"
                else:
                    text_overlay = "WAIT UNTIL THE TWIST 👀"

            scene_clip = compositor.create_scene_clip(
                video_path=scene.video_url or "",
                image_path=scene.image_url or "",
                audio_path=scene.audio_url or "",
                title=scene_title,
                source_text=scene.text or scene_title,
                order=scene.order,
                text_overlay=text_overlay,
            )
            clips.append(scene_clip)

        if not clips:
            raise ValueError(f"No valid scene clips generated for script {script_id}")

        # ── Extract Series Info for Overlays (single-pass render) ──
        series_name = None
        series_emoji = "😂"
        try:
            series_info = script_data.get("series_info") or {}
            if not series_info:
                from app.services.scriptwriter.entertainment_prompts import get_series_for_subreddit
                # Fallback 1: check source article keywords JSON in DB
                art_ids_raw = getattr(script, "article_ids", "[]") or "[]"
                try:
                    art_ids = _json.loads(art_ids_raw)
                except Exception:
                    art_ids = []
                if art_ids:
                    from app.models.article import NewsArticle
                    art_res = await db.execute(select(NewsArticle).where(NewsArticle.id.in_(art_ids)))
                    for art in art_res.scalars().all():
                        if art.keywords:
                            try:
                                kw = _json.loads(art.keywords)
                                sub_or_type = kw.get("subreddit") or (
                                    "jokeapi" if kw.get("content_type") == "joke" or kw.get("source") == "jokeapi" else ""
                                ) or (
                                    "showerthoughts" if kw.get("content_type") == "observational" else ""
                                )
                                if sub_or_type:
                                    series_info = get_series_for_subreddit(sub_or_type)
                                    break
                            except Exception:
                                pass
                # Fallback 2: check topic summary keywords
                if not series_info:
                    topic = getattr(script, "topic_summary", "") or ""
                    for sub_test in ["pettyrevenge", "prorevenge", "amitheasshole", "tifu",
                                     "maliciouscompliance", "choosingbeggars", "dadjokes", "jokes",
                                     "showerthoughts", "clevercomebacks", "facepalm"]:
                        if sub_test.lower() in topic.lower():
                            series_info = get_series_for_subreddit(sub_test)
                            break
            if series_info:
                series_name = series_info.get("name")
                series_emoji = series_info.get("emoji", "😂")
        except Exception as e:
            logger.debug(f"Series info extraction skipped: {e}")

        # Build overlays cleanly (skip top series pill on ultra-short Shorts < 20s so Frame 0 stays uncluttered!)
        scene_durations = [float(getattr(c, "duration", 0) or 0) for c in clips]
        total_duration = sum(scene_durations) or sum(s.duration for s in scenes if s.duration)
        top_overlays = []
        try:
            if compositor.video_format == "regular" or total_duration >= 20.0:
                series_pill = compositor._create_series_pill_overlay(
                    series_name or "", series_emoji, total_duration
                )
                if series_pill:
                    top_overlays.append(series_pill)
                    logger.info(f"🏷️ Series pill added: {series_emoji} {series_name}")

            sub_overlay = compositor._create_subscribe_overlay(
                total_duration, series_name=series_name
            )
            if sub_overlay:
                top_overlays.append(sub_overlay)
                logger.info("🔔 Subscribe CTA overlay added in safe zone")
        except Exception as e:
            logger.warning(f"Video overlay creation skipped: {e}")

        # Single-pass render — no intro/outro padding, no double re-encode
        video_path = compositor.render_video(
            clips, f"news_{script_id}", overlays=top_overlays if top_overlays else None
        )

        # Mix upbeat background music + Frame-0 hook pop + scene whooshes + punchline boom (`-c:v copy`)
        try:
            from app.services.voice.audio_designer import AudioDesigner
            designer = AudioDesigner()
            designer.enhance_video_audio(
                video_path,
                scene_durations,
                is_shorts=(compositor.video_format != "regular"),
            )
        except Exception as audio_fx_err:
            logger.warning(f"Audio FX mix skipped: {audio_fx_err}")

        # Generate subtitles from the full audio (kept as separate SRT for platforms that use it)
        subtitle_path = None
        all_audio_paths = [s.audio_url for s in scenes if s.audio_url]
        if all_audio_paths:
            # Use the video file itself for transcription
            subtitle_path = generate_subtitles(video_path)

        # Calculate final video stats — no intro/outro padding
        file_size = Path(video_path).stat().st_size

        # Create video record
        video = Video(
            script_id=script_id,
            file_path=video_path,
            subtitle_path=subtitle_path,
            duration=total_duration,
            resolution=f"{compositor.width}x{compositor.height}",
            fps=compositor.fps,
            file_size=file_size,
            codec="h264",
            status="ready",
        )
        db.add(video)
        await db.flush()

        # Update script status
        script.status = "used"

        await db.commit()
        logger.info(f"💾 Video saved: ID={video.id}, path={video_path}, duration={total_duration:.1f}s (no intro/outro)")

        return video.id
