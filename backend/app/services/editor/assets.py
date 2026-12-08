"""
Stateside Smiles — Video Editor Assets (2026 Algorithm Optimized)

Manages branding assets, colors, fonts, and templates
used throughout the video editing pipeline.

Supports dual format: YouTube Shorts (9:16) + Regular (16:9).

2026 OPTIMIZATION:
- Zero intro/outro duration (every second is content)
- 60fps for smoother mobile playback
- CRF 15 for sharper quality on high-DPI mobile screens
- Comedy caption styling with vibrant colors
- Meme-style text overlay configuration
"""

from pathlib import Path

from app.core.config import settings

# ── Paths ──────────────────────────────────────────────
MEDIA_ROOT = Path(settings.media_root)
INTRO_DIR = MEDIA_ROOT / "intro"
OUTRO_DIR = MEDIA_ROOT / "outro"
FONTS_DIR = MEDIA_ROOT / "fonts"
LOGOS_DIR = MEDIA_ROOT / "logos"

# ── Brand Colors (Vibrant Comedy Palette) ──────────────
COLORS = {
    "primary": "#1A1A2E",        # Deep dark background
    "secondary": "#16213E",      # Dark blue
    "accent": "#F59E0B",         # Bright amber/gold
    "accent_alt": "#EC4899",     # Hot pink
    "accent_teal": "#14B8A6",    # Teal
    "accent_purple": "#A855F7",  # Purple
    "warning": "#F97316",        # Orange
    "danger": "#EF4444",         # Red
    "success": "#10B981",        # Emerald green
    "text_primary": "#FFFFFF",   # White text
    "text_secondary": "#D1D5DB", # Light gray text
    "lower_third_bg": "#1A1A2ECC",   # Semi-transparent dark
    "caption_bg": "#000000AA",   # Semi-transparent black
    "caption_highlight": "#FFD700",  # Gold for emphasized words
    "meme_text": "#FFFFFF",      # White meme text
    "meme_outline": "#000000",   # Black meme text outline
    "text_overlay_bg": "#000000CC",  # Semi-transparent for text hooks
    "gradient_start": "#A855F7", # Purple gradient start
    "gradient_end": "#EC4899",   # Pink gradient end
}

# ── Typography ─────────────────────────────────────────
FONTS = {
    "title": "DejaVuSans-Bold.ttf",       # Scene titles
    "body": "DejaVuSans.ttf",             # Body text
    "lower_third": "DejaVuSans-Bold.ttf",  # Lower third text
    "stat": "DejaVuSans-Bold.ttf",        # Statistics overlay
    "caption": "DejaVuSans-Bold.ttf",     # Burned-in captions
    "meme": "DejaVuSans-Bold.ttf",        # Meme text (Impact preferred)
}

# Default font sizes (scaled for vertical canvas)
FONT_SIZES = {
    "title": 64,
    "subtitle": 42,
    "body": 34,
    "caption": 65,              # Large for mobile readability
    "caption_min": 55,
    "lower_third_name": 34,
    "lower_third_title": 26,
    "watermark": 22,
    "text_overlay": 48,         # Text overlay hooks
    "meme_top": 72,             # Meme top text
    "meme_bottom": 72,          # Meme bottom text
}

# ── Video Settings (YouTube Shorts 9:16 — Primary) ──────
VIDEO_CONFIG = {
    "width": getattr(settings, "video_width", 1080),
    "height": getattr(settings, "video_height", 1920),
    "fps": 60,                  # 60fps for smoother mobile playback
    "codec": "libx264",
    "audio_codec": "aac",
    "audio_bitrate": "192k",
    "video_bitrate": "15M",
    "pixel_format": "yuv420p",
    "preset": "medium",
    "crf": 15,
}

# ── Regular Video Settings (16:9 Landscape) ─────────────
REGULAR_VIDEO_CONFIG = {
    "width": getattr(settings, "regular_video_width", 1920),
    "height": getattr(settings, "regular_video_height", 1080),
    "fps": 30,                  # 30fps is fine for regular videos
    "codec": "libx264",
    "audio_codec": "aac",
    "audio_bitrate": "192k",
    "video_bitrate": "12M",
    "pixel_format": "yuv420p",
    "preset": "medium",
    "crf": 18,
}

# ── Transition Settings ────────────────────────────────
TRANSITIONS = {
    "default": "crossfade",
    "crossfade_duration": 0.2,   # Fast transitions for comedy pacing
    "fade_in_duration": 0.0,     # No fade in — start instantly
    "fade_out_duration": 0.0,    # No fade out — loop seamlessly
}

# ── Lower Third Settings (Stateside Smiles Branding) ──
LOWER_THIRD = {
    "position_x": 40,
    "position_y": 1320,
    "padding": 20,
    "bar_height": 6,
    "bar_color": COLORS["accent"],      # Amber/Gold accent bar
    "bg_color": "#1A1A2ECC",
    "text_color": COLORS["text_primary"],
    "duration": 4.0,
    "fade_duration": 0.3,
    "channel_name": "Stateside Smiles",
}

# ── Caption Settings (Burned-in Kinetic Captions) ──────
CAPTION_CONFIG = {
    "font_size": 68,
    "font_color": "#FFFFFF",
    "highlight_color": "#FFD700",   # Gold highlight
    "stroke_color": "#000000",
    "stroke_width": 5,
    "bg_color": None,               # Stroke-only style
    "position_y": 940,
    "max_words_per_line": 3,
    "animation": "word_by_word",
    "shadow_offset": 3,
}

# ── Text Overlay Hook Settings ─────────────────────────
TEXT_OVERLAY_CONFIG = {
    "font_size": 48,
    "font_color": "#FFFFFF",
    "bg_color": "#000000AA",
    "border_radius": 16,
    "position_y": 480,
    "padding_x": 32,
    "padding_y": 16,
    "duration": 2.0,
    "fade_in": 0.15,
}

# ── Meme Overlay Settings ──────────────────────────────
MEME_OVERLAY_CONFIG = {
    "top_text_size": 72,
    "bottom_text_size": 72,
    "font_color": "#FFFFFF",
    "outline_color": "#000000",
    "outline_width": 4,
    "top_margin": 30,
    "bottom_margin": 50,
}

# ── Subscribe CTA Overlay (Safe-zone placement above YouTube mobile UI) ───
# Placed at y=1480 (440px from bottom on 1080x1920) so it sits cleanly ABOVE
# YouTube Shorts' bottom channel/Subscribe UI bar and stays visible for 2.5s
# right at the payoff/laugh moment.
SUBSCRIBE_OVERLAY_CONFIG = {
    "text": "😂 Subscribe to Stateside Smiles! 👇",  # Series-aware CTA set dynamically
    "font_size": 36,
    "font_color": "#FFFFFF",
    "bg_color": "#EC4899EE",       # Hot pink, high-visibility
    "border_radius": 22,
    "position_y_offset": 440,      # Above YouTube Shorts bottom UI overlay (y=1480 on 1920px)
    "padding_x": 36,
    "padding_y": 14,
    "duration": 2.5,               # Readable 2.5s window right as punchline lands
    "fade_in": 0.15,
    "placement": "mid_video",       # Shown at payoff ratio
    "mid_video_ratio": 0.65,        # Show at 65% of total duration (near payoff)
}

# ── Series Pill Overlay (Top of screen, first 4 seconds) ──
# Shows the recurring series name to build brand recognition
# e.g., "🏆 Petty Revenge Hall of Fame"
SERIES_PILL_CONFIG = {
    "font_size": 28,
    "font_color": "#FFFFFF",
    "bg_color": "#7C3AEDDD",       # Purple, semi-transparent
    "border_radius": 16,
    "position_y": 110,             # Below phone status bar safe zone
    "padding_x": 24,
    "padding_y": 10,
    "duration": 3.5,               # Show for first 3.5 seconds
    "fade_in": 0.2,
}

# ── Intro/Outro (REMOVED — every second is content) ───
INTRO_DURATION = 0.0
OUTRO_DURATION = 0.0

# ── Hook Frame Overlay (Scene 1 — Scroll-Stopper at t=0) ──
# Sleek high-contrast dark-glass & gold banner at frame 0 of Scene 1.
# Stands out cleanly in the Shorts feed without looking like red spam.
HOOK_FRAME_CONFIG = {
    "font_size": 72,              # Bold & legible without overflowing mobile screen
    "font_color": "#FFD700",      # High-contrast viral gold
    "bg_color": "#111827EB",      # Sleek dark charcoal glass
    "border_color": "#FFD700FF",  # Gold accent border
    "border_radius": 20,
    "position_y": 260,            # Upper-third safe zone — clear of captions & status bar
    "padding_x": 38,
    "padding_y": 18,
    "duration": 1.8,              # First 1.8 seconds
    "start_time": 0.0,            # Frame 0 — no delay
}
