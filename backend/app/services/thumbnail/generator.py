"""
Stateside Smiles — Thumbnail Generator (Views-Optimized Edition)

Generates multiple YouTube thumbnail variants using FLUX/SDXL,
composites aggressive text overlays with Pillow, scores predicted CTR
with an enhanced multi-signal heuristic, and selects the best one.

VIEWS OPTIMIZATION: Red BREAKING badges, emoji overlays, larger bolder text,
higher contrast, and improved CTR prediction scoring.
"""

import json
import logging
import math
import uuid
from pathlib import Path
from typing import Optional

import re
from PIL import Image, ImageDraw, ImageEnhance, ImageFont
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import async_session_factory
from app.models.script import Script
from app.models.video import Video
from app.models.thumbnail import Thumbnail
from app.services.visuals.image_generator import ImageGenerator
from app.services.scriptwriter.prompts import THUMBNAIL_PROMPT_TEMPLATE
from app.services.scriptwriter.entertainment_prompts import ENTERTAINMENT_THUMBNAIL_PROMPT

logger = logging.getLogger(__name__)

# Thumbnail specs (YouTube Shorts 9:16)
THUMB_WIDTH = 1080
THUMB_HEIGHT = 1920
NUM_VARIANTS = 3

# Badge styles — comedy-focused for entertainment channel
BADGE_STYLES = [
    {"text": "😂 SO FUNNY", "bg": (236, 72, 153), "border": (244, 114, 182)},     # Hot pink
    {"text": "💀 I'M DONE", "bg": (124, 58, 237), "border": (167, 139, 250)},      # Purple
    {"text": "🤣 NO WAY", "bg": (245, 158, 11), "border": (251, 191, 36)},         # Amber
]


class ThumbnailGenerator:
    """Generates and scores YouTube thumbnail/cover variants for Shorts."""

    def __init__(self):
        self.image_gen = ImageGenerator()
        self.output_dir = Path(settings.generated_dir) / "thumbnails"
        self.output_dir.mkdir(parents=True, exist_ok=True)

    async def generate_variants(
        self,
        topic: str,
        title: str,
        num_variants: int = NUM_VARIANTS,
        video_format: str = "shorts",
        hook_text: str = None,
    ) -> list[dict]:
        """Generate multiple high-CTR thumbnail variants and score them."""
        variants = []
        target_aspect = "16:9" if video_format == "regular" else "9:16"
        aspect_desc = "16:9 horizontal widescreen" if video_format == "regular" else "9:16 vertical"
        mode = getattr(settings, "content_mode", "entertainment")

        # Distill a punchy 2-4 word visual hook distinct from the full title
        visual_hook = (hook_text or "").strip() or self._extract_thumbnail_hook(title, topic)

        for i in range(num_variants):
            prompt_suffix = [
                "Hilarious expressive close-up with vivid vibrant colors, high-key studio lighting, and comical disbelief",
                "Wide-angle chaotic funny scene with clear visual punchline and bold contrast",
                "Priceless funny reaction with exaggerated facial expression and bright neon comedy pop lighting",
            ]
            if mode == "entertainment":
                prompt = ENTERTAINMENT_THUMBNAIL_PROMPT.format(
                    topic=topic,
                    aspect_ratio=aspect_desc,
                )
            else:
                prompt = THUMBNAIL_PROMPT_TEMPLATE.format(topic=topic)
            if i < len(prompt_suffix):
                prompt += f"\nStyle variation: {prompt_suffix[i]}"

            # Generate base image with format-appropriate aspect ratio
            image_path = await self.image_gen.generate_image(
                prompt=prompt,
                aspect_ratio=target_aspect,
                title=visual_hook,
                search_keywords=topic,
            )

            if image_path:
                badge_style = BADGE_STYLES[i % len(BADGE_STYLES)]
                final_path = self._add_text_overlay(
                    image_path,
                    title,
                    badge_style,
                    video_format=video_format,
                    hook_text=visual_hook,
                )
                if final_path:
                    score = self._predict_ctr(title, i, badge_style)
                    variants.append({
                        "file_path": final_path,
                        "prompt": prompt[:500],
                        "predicted_ctr": score,
                    })

        # Sort by predicted CTR
        variants.sort(key=lambda x: x["predicted_ctr"], reverse=True)

        logger.info(
            f"🖼️ Generated {len(variants)} thumbnail variants ({target_aspect}) "
            f"(best CTR: {variants[0]['predicted_ctr']:.3f}, hook='{visual_hook}')"
            if variants else "No thumbnails generated"
        )

        return variants

    def _extract_thumbnail_hook(self, title: str, topic: str = "") -> str:
        """Distill a punchy 2-4 word visual thumbnail hook distinct from the full title.

        Repeating a full 8-word title inside the thumbnail shrinks font size and lowers CTR.
        High-CTR thumbnails pair a 2-4 word emotional trigger with an expressive visual.
        """
        raw = re.sub(r'#shorts\b', '', (title or topic or ""), flags=re.IGNORECASE).strip()
        raw_lower = raw.lower()

        if any(w in raw_lower for w in ["revenge", "karma", "petty", "fired", "quit", "boss"]):
            return "INSTANT KARMA 💀"
        if any(w in raw_lower for w in ["regret", "mistake", "ruined", "wrong", "caught"]):
            return "BIG MISTAKE 💀"
        if any(w in raw_lower for w in ["astronaut", "joke", "pun", "laugh", "smile"]):
            return "WAIT FOR IT 😂"
        if any(w in raw_lower for w in ["wife", "husband", "toddler", "baby", "kid", "mom", "dad"]):
            return "SO REAL 😭"
        if "?" in raw:
            # Grab the core 3-4 words before '?' for tight mobile legibility
            words = re.sub(r'[^\w\s?]', '', raw).split()
            short = " ".join(words[-3:]) if len(words) >= 4 else " ".join(words)
            return f"{short.upper()}?!"[:22]

        words = [w for w in re.sub(r'[^\w\s]', '', raw).split() if len(w) > 1]
        if len(words) >= 3:
            return (" ".join(words[:3]) + " 💀").upper()
        return "NO WAY 💀"

    def _add_text_overlay(
        self,
        image_path: str,
        title: str,
        badge_style: dict = None,
        video_format: str = "shorts",
        hook_text: str = None,
    ) -> Optional[str]:
        """Add high-CTR contrast enhancement, clean badge, and bold 2-4 word hook text."""
        try:
            import textwrap

            is_regular = video_format == "regular"
            thumb_w = 1280 if is_regular else THUMB_WIDTH
            thumb_h = 720 if is_regular else THUMB_HEIGHT

            img = Image.open(image_path).convert("RGB")
            img = img.resize((thumb_w, thumb_h), Image.LANCZOS)

            # Boost color vibrancy and contrast so thumbnail pops at small feed sizes
            img = ImageEnhance.Color(img).enhance(1.22)
            img = ImageEnhance.Contrast(img).enhance(1.12)

            font_names = [
                "impact.ttf",
                "Impact.ttf",
                "C:\\Windows\\Fonts\\impact.ttf",
                "arialbd.ttf",
                "DejaVuSans-Bold.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                "C:\\Windows\\Fonts\\arialbd.ttf",
            ]
            font = None
            font_badge = None
            main_sz = 112 if is_regular else 118
            badge_sz = 34 if is_regular else 40
            for fn in font_names:
                try:
                    font = ImageFont.truetype(fn, main_sz)
                    font_badge = ImageFont.truetype(fn, badge_sz)
                    break
                except Exception:
                    continue
            if font is None:
                font = ImageFont.load_default()
                font_badge = font

            # Subtle bottom gradient ONLY in lower 28% for text contrast (keeps upper subject bright!)
            vignette = Image.new("RGBA", (thumb_w, thumb_h), (0, 0, 0, 0))
            vignette_draw = ImageDraw.Draw(vignette)
            gradient_start = int(thumb_h * 0.68)
            for y in range(gradient_start, thumb_h):
                alpha = int(175 * (y - gradient_start) / max(1, thumb_h - gradient_start))
                vignette_draw.line([(0, y), (thumb_w, y)], fill=(0, 0, 0, alpha))

            img = img.convert("RGBA")
            img = Image.alpha_composite(img, vignette)
            draw = ImageDraw.Draw(img)

            # === HIGH-CONTRAST BADGE (top-left for 16:9, top-center for 9:16) ===
            if badge_style:
                badge_text = badge_style["text"]
                badge_bg = badge_style["bg"]
                badge_border = badge_style["border"]
                badge_w = 340 if is_regular else 420
                badge_h = 56 if is_regular else 66
                badge_x = 36 if is_regular else (thumb_w - badge_w) // 2
                badge_y = 32 if is_regular else 110

                draw.rounded_rectangle(
                    [(badge_x + 3, badge_y + 3), (badge_x + badge_w + 3, badge_y + badge_h + 3)],
                    radius=14, fill=(0, 0, 0, 160),
                )
                draw.rounded_rectangle(
                    [(badge_x, badge_y), (badge_x + badge_w, badge_y + badge_h)],
                    radius=14, fill=(*badge_bg, 245), outline=(*badge_border, 255), width=3,
                )
                draw.text(
                    (badge_x + badge_w // 2, badge_y + badge_h // 2),
                    badge_text, font=font_badge, fill=(255, 255, 255, 255), anchor="mm",
                )

            # === BIG 2-4 WORD HOOK TEXT (high-visibility yellow/white alternating with thick stroke) ===
            display_hook = (hook_text or "").strip() or self._extract_thumbnail_hook(title)
            wrap_width = 18 if is_regular else 15
            lines = textwrap.wrap(display_hook, width=wrap_width)[:2]
            if not lines:
                lines = [display_hook]

            # Shrink font slightly if any wrapped line is wider than canvas safe width
            max_allowed_w = thumb_w - 80
            cur_font = font
            cur_sz = main_sz
            while cur_sz > 56:
                too_wide = False
                for line in lines:
                    try:
                        lb = draw.textbbox((0, 0), line, font=cur_font)
                        if (lb[2] - lb[0]) > max_allowed_w:
                            too_wide = True
                            break
                    except Exception:
                        break
                if not too_wide:
                    break
                cur_sz -= 8
                for fn in font_names:
                    try:
                        cur_font = ImageFont.truetype(fn, cur_sz)
                        break
                    except Exception:
                        continue

            line_spacing = int(cur_sz * 1.08)
            total_text_h = len(lines) * line_spacing
            bottom_pad = 45 if is_regular else 180
            start_y = thumb_h - bottom_pad - total_text_h

            for i, line in enumerate(lines):
                cur_y = start_y + i * line_spacing
                fill_color = (255, 215, 0, 255) if i == 0 else (255, 255, 255, 255)
                # Drop shadow
                draw.text(
                    (thumb_w // 2 + 5, cur_y + 5),
                    line, font=cur_font, fill=(0, 0, 0, 210), anchor="mt",
                )
                # Bold text with heavy black outline
                draw.text(
                    (thumb_w // 2, cur_y),
                    line,
                    font=cur_font,
                    fill=fill_color,
                    stroke_width=9,
                    stroke_fill=(0, 0, 0, 255),
                    anchor="mt",
                )

            # Save
            file_name = f"thumb_{uuid.uuid4().hex}.jpg"
            file_path = self.output_dir / file_name
            img = img.convert("RGB")
            img.save(str(file_path), "JPEG", quality=95)

            return str(file_path)

        except Exception as e:
            logger.error(f"Thumbnail text overlay failed: {e}")
            return image_path  # Return original image as fallback

    def _predict_ctr(
        self, title: str, variant_idx: int, badge_style: dict = None
    ) -> float:
        """
        Predict click-through rate for a thumbnail variant.
        Enhanced multi-signal heuristic scoring for YouTube Shorts.
        """
        score = 0.5
        title_lower = title.lower()

        # Title length scoring (under 40 chars optimal for Shorts)
        title_len = len(title)
        if title_len < 40:
            score += 0.15
        elif title_len < 55:
            score += 0.05
        elif title_len > 70:
            score -= 0.10

        # Reward high-impact comedy power words (tiered)
        high_impact = [
            "funniest", "hilarious", "insane", "epic", "unbelievable",
            "craziest", "wildest", "legendary", "impossible", "cursed",
        ]
        medium_impact = [
            "fail", "wholesome", "relatable", "accurate", "caught",
            "exposed", "real", "valid", "goated", "incredible",
        ]
        low_impact = [
            "viral", "trending", "new", "memes", "funny", "comedy", "latest",
        ]
        
        if any(word in title_lower for word in high_impact):
            score += 0.15
        elif any(word in title_lower for word in medium_impact):
            score += 0.10
        elif any(word in title_lower for word in low_impact):
            score += 0.05

        # Variant composition bonus (close-up > wide > emotional)
        variant_bonus = [0.12, 0.06, 0.09]  # Close-up, wide, emotional
        if variant_idx < len(variant_bonus):
            score += variant_bonus[variant_idx]

        # Numbers in title (proven CTR boost)
        if any(c.isdigit() for c in title):
            score += 0.10

        # Question mark (curiosity gap)
        if "?" in title:
            score += 0.08

        # Badge style impact (comedy badges)
        if badge_style:
            if "SO FUNNY" in badge_style.get("text", ""):
                score += 0.08  # Hot pink comedy badge is highest CTR
            elif "I'M DONE" in badge_style.get("text", ""):
                score += 0.07
            else:
                score += 0.05

        # Penalty for generic/boring words
        boring_words = ["daily", "briefing", "report", "summary", "weekly"]
        if any(word in title_lower for word in boring_words):
            score -= 0.08

        return min(max(score, 0.1), 1.0)


async def generate_thumbnails(video_id: int) -> int:
    """
    Main thumbnail generation entry point called by Celery task.
    Generates variants, scores them, and saves to DB.

    Returns the selected thumbnail ID.
    """
    generator = ThumbnailGenerator()

    async with async_session_factory() as db:
        video = await db.get(Video, video_id)
        if not video:
            raise ValueError(f"Video {video_id} not found")

        script = await db.get(Script, video.script_id)
        if not script:
            raise ValueError(f"Script {video.script_id} not found")

        video_format = getattr(script, "video_format", "shorts") or "shorts"

        variants = await generator.generate_variants(
            topic=script.topic_summary,
            title=script.title,
            video_format=video_format,
        )

        if not variants:
            logger.error(f"No thumbnails generated for video {video_id}")
            return -1

        selected_id = None
        for i, variant in enumerate(variants):
            is_best = i == 0  # First is highest CTR
            thumb = Thumbnail(
                video_id=video_id,
                file_path=variant["file_path"],
                prompt=variant.get("prompt"),
                predicted_ctr=variant["predicted_ctr"],
                is_selected=is_best,
            )
            db.add(thumb)
            await db.flush()
            if is_best:
                selected_id = thumb.id

        await db.commit()
        logger.info(
            f"💾 Saved {len(variants)} thumbnails for video {video_id} "
            f"(selected: #{selected_id})"
        )

        return selected_id
