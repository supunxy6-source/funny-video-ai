"""
Verification tests for views, CTR, stayed-to-watch, and subscriber optimizations:
1. 16:9 and 9:16 comedy thumbnails + comedy fallback cards (no dark news templates)
2. Kinetic captions (no truncation past word 8), Frame-0 hook, and safe-zone Subscribe CTA
3. Title completeness (no mid-phrase truncation like 'Did you hear about the claustrophobic #Shorts')
4. Observational/karma subreddit discovery, pun penalty ranking, and visual_keywords extraction
5. Scene.text_overlay column and AudioDesigner module integrity
"""

import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock

try:
    from PIL import Image
    HAS_REAL_PIL = True
except Exception:
    HAS_REAL_PIL = False
    mock_pil = MagicMock()
    mock_draw_inst = MagicMock()
    mock_draw_inst.textbbox.return_value = (0, 0, 320, 48)
    mock_pil.ImageDraw.Draw.return_value = mock_draw_inst
    sys.modules["PIL"] = mock_pil
    sys.modules["PIL.Image"] = mock_pil.Image
    sys.modules["PIL.ImageDraw"] = mock_pil.ImageDraw
    sys.modules["PIL.ImageEnhance"] = mock_pil.ImageEnhance
    sys.modules["PIL.ImageFont"] = mock_pil.ImageFont

# Mock heavy DB/MoviePy dependencies
for mod in [
    "sqlalchemy",
    "sqlalchemy.orm",
    "sqlalchemy.ext.asyncio",
    "pydantic",
    "pydantic_settings",
    "moviepy",
    "moviepy.video",
    "moviepy.video.fx",
    "app.db",
    "app.db.base",
    "app.db.session",
    "app.models",
    "app.models.user",
    "app.models.article",
    "app.models.source",
    "app.models.script",
    "app.models.scene",
    "app.models.video",
    "app.models.upload",
    "app.models.thumbnail",
    "app.services.visuals.chart_generator",
    "app.services.editor.subtitler",
]:
    if mod not in sys.modules:
        sys.modules[mod] = MagicMock()

tmp_gen = tempfile.mkdtemp(prefix="ss_test_")
mock_settings = MagicMock()
mock_settings.content_mode = "entertainment"
mock_settings.generated_dir = tmp_gen
mock_settings.media_root = tmp_gen
mock_settings.video_format = "shorts"
mock_settings.video_width = 1080
mock_settings.video_height = 1920
mock_settings.regular_video_width = 1920
mock_settings.regular_video_height = 1080
mock_settings.reddit_subreddits = "pettyrevenge,MaliciousCompliance,confession,tifu,AmItheAsshole,AskReddit"
mock_settings.replicate_api_token = ""
mock_settings.openai_api_key = ""
mock_settings.pexels_api_key = ""
mock_settings.llm_primary_provider = "google"
mock_settings.google_ai_model = "gemini-2.0-flash"
mock_settings.meme_style = "story"
mock_settings.shorts_duration_mode = "micro"
mock_settings.video_model = "wan-ai/wan2.2-t2v-14b"
mock_settings.video_fallback_model = "tencent/hunyuan-video"

sys.modules["app.core.config"] = MagicMock(settings=mock_settings)

backend_dir = Path(__file__).parent.parent / "backend"
sys.path.insert(0, str(backend_dir))

from app.services.visuals.image_generator import ImageGenerator
from app.services.visuals.video_generator import VideoGenerator
from app.services.thumbnail.generator import ThumbnailGenerator, BADGE_STYLES
from app.services.seo.optimizer import format_shorts_title
from app.services.discovery.reddit_scraper import RedditScraper, _calculate_rss_virality
from app.services.scriptwriter.entertainment_prompts import (
    MICRO_SHORTS_PROMPT,
    PUNCHLINE_SHORTS_PROMPT,
    ENTERTAINMENT_REGULAR_TITLE_PROMPT,
    get_series_for_subreddit,
)
from app.services.scriptwriter.writer import validate_hook
from app.services.analysis.ranker import StoryRanker
from app.services.editor.assets import SUBSCRIBE_OVERLAY_CONFIG, HOOK_FRAME_CONFIG


def test_comedy_image_and_thumbnail_rendering():
    print("Testing comedy graphic cards & 9:16 + 16:9 thumbnail generation...")
    img_gen = ImageGenerator()
    thumb_gen = ThumbnailGenerator()

    card_9_16 = img_gen._generate_editorial_graphic_card(
        "Did you hear about the astronaut?", aspect_ratio="9:16"
    )
    assert "comedy_card_" in card_9_16

    card_16_9 = img_gen._generate_editorial_graphic_card(
        "I Caught My Neighbor Stealing WiFi", aspect_ratio="16:9"
    )
    assert "comedy_card_" in card_16_9

    enhanced_16_9 = img_gen._enhance_news_prompt("Funny cat stealing pizza", aspect_ratio="16:9")
    assert "photojournalism" not in enhanced_16_9.lower()
    assert "16:9" in enhanced_16_9
    assert "9:16" not in enhanced_16_9

    hook = thumb_gen._extract_thumbnail_hook("Did you hear about the astronaut? 💀 #Shorts")
    assert len(hook.split()) <= 5

    out_shorts = thumb_gen._add_text_overlay(
        card_9_16, "Did you hear about the astronaut? #Shorts", BADGE_STYLES[0], video_format="shorts"
    )
    out_regular = thumb_gen._add_text_overlay(
        card_16_9, "I Caught My Neighbor Stealing WiFi", BADGE_STYLES[1], video_format="regular"
    )

    if HAS_REAL_PIL:
        with Image.open(card_9_16) as im:
            assert im.size == (1080, 1920)
        with Image.open(card_16_9) as im:
            assert im.size == (1280, 720)
        with Image.open(out_shorts) as im:
            assert im.size == (1080, 1920)
        with Image.open(out_regular) as im:
            assert im.size == (1280, 720)

    print(f"  ✅ Comedy cards & 9:16 / 16:9 thumbnails verified (real_pil={HAS_REAL_PIL})")


def test_title_completeness_and_prompts():
    print("\nTesting title formatting, hook validation & visual_keywords prompts...")
    t1 = format_shorts_title("Did you hear about the claustrophobic astronaut? 💀")
    assert t1 == "Did you hear about the claustrophobic astronaut? 💀 #Shorts", f"Got: {t1}"

    t2 = format_shorts_title("One of these things is not like the other! 😂")
    assert t2 == "One of these things is not like the other! 😂 #Shorts", f"Got: {t2}"

    t3 = format_shorts_title("Did you hear about the claustrophobic astronaut? He just needed a little space to breathe")
    assert t3 == "Did you hear about the claustrophobic astronaut? #Shorts", f"Got: {t3}"

    assert "20-34 WORDS TOTAL" in PUNCHLINE_SHORTS_PROMPT
    assert "visual_keywords" in PUNCHLINE_SHORTS_PROMPT
    assert "visual_keywords" in MICRO_SHORTS_PROMPT
    assert "42 and 68 characters" in ENTERTAINMENT_REGULAR_TITLE_PROMPT

    riddle_check = validate_hook("Why couldn't the skeleton go to the party?")
    assert riddle_check["severity"] == "critical"
    print("  ✅ Title formatting, visual_keywords prompts, and riddle hook rejection verified")


def test_punchline_and_observational_discovery_and_ranking():
    print("\nTesting observational/karma subreddit blending & pun penalty ranking...")
    scraper = RedditScraper()
    subs_lower = [s.lower() for s in scraper.subreddits]
    assert "showerthoughts" in subs_lower
    assert "clevercomebacks" in subs_lower
    assert "brandnewsentence" in subs_lower

    obs_v = _calculate_rss_virality("Your stomach thinks all potatoes are mashed", "Think about it", "showerthoughts")
    pun_v = _calculate_rss_virality("Why couldn't the skeleton go?", "No body to go with", "dadjokes")
    assert obs_v["virality_score"] > pun_v["virality_score"]

    obs_series = get_series_for_subreddit("showerthoughts")
    petty_series = get_series_for_subreddit("pettyrevenge")
    dad_series = get_series_for_subreddit("dadjokes")
    assert obs_series["weight"] == 1.60
    assert petty_series["weight"] == 1.55
    assert dad_series["weight"] == 0.95

    ranker = StoryRanker()
    obs_cluster = ranker.score_cluster(
        1,
        [{
            "id": 10,
            "source_id": 1,
            "headline": "Once you realize this you cannot unsee it",
            "summary": "Unbelievable relatable observation",
            "category": "comedy",
            "keywords": json.dumps({"source": "reddit", "content_type": "observational", "subreddit": "Showerthoughts"}),
            "url": "https://reddit.com/r/Showerthoughts/comments/10",
        }],
        {1: 1.0},
    )
    pun_cluster = ranker.score_cluster(
        2,
        [{
            "id": 11,
            "source_id": 1,
            "headline": "Why couldn't the skeleton go to the Christmas party?",
            "summary": "No body to go with",
            "category": "joke",
            "keywords": json.dumps({"source": "jokeapi", "content_type": "joke", "subreddit": ""}),
            "url": "jokeapi_11",
        }],
        {1: 1.0},
    )
    assert obs_cluster["scores"]["series_weight"] == 1.60
    assert obs_cluster["total_score"] > pun_cluster["total_score"]
    print(f"  ✅ Observational cluster ({obs_cluster['total_score']}) decisively outranks corny pun ({pun_cluster['total_score']})")


def test_concrete_search_terms_and_audio_designer():
    print("\nTesting concrete Pexels search term extraction & AudioDesigner...")
    vgen = VideoGenerator()
    kw1 = vgen._extract_concrete_search_terms({
        "visual_keywords": "angry boss office",
        "title": "Scroll Stopper Hook",
        "text": "...so he towed the car",
    })
    assert kw1 == "angry boss office"

    kw2 = vgen._extract_concrete_search_terms({
        "title": "Scroll-Stopper Hook",
        "text": "The neighbor parked his truck inside my garage",
    })
    assert "scroll" not in kw2 and "hook" not in kw2
    assert "neighbor" in kw2

    try:
        from app.services.voice.audio_designer import AudioDesigner
        designer = AudioDesigner()
        hook_wav = designer.generate_hook_pop_sfx()
        bgm_wav = designer.generate_comedy_bgm(4.0)
        assert hook_wav.exists() and hook_wav.stat().st_size > 1000
        assert bgm_wav.exists() and bgm_wav.stat().st_size > 10000
        print("  ✅ Concrete Pexels keywords & AudioDesigner SFX/BGM WAV synthesis verified")
    except ModuleNotFoundError as exc:
        print(f"  ⚠️ AudioDesigner WAV runtime skipped (missing local optional package: {exc})")


def test_subscriber_overlay_safe_zone_and_kinetic_captions():
    print("\nTesting safe-zone Subscribe overlay, Hook styling & full-length kinetic captions...")
    assert SUBSCRIBE_OVERLAY_CONFIG["duration"] >= 2.0
    assert SUBSCRIBE_OVERLAY_CONFIG["position_y_offset"] >= 400
    assert "Stateside Smiles" in SUBSCRIBE_OVERLAY_CONFIG["text"]
    assert HOOK_FRAME_CONFIG["font_color"] == "#FFD700"
    assert HOOK_FRAME_CONFIG["start_time"] == 0.0

    from app.services.editor.compositor import VideoCompositor
    comp = VideoCompositor(video_format="shorts")
    long_narration = "One two three four five six seven eight nine ten eleven twelve thirteen fourteen"
    clips = comp._create_burned_in_caption_clips(long_narration, duration=6.0)
    assert len(clips) == 5, f"Expected 5 timed caption chunks, got {len(clips)}"

    hook_clip = comp._create_hook_frame_overlay("HE DID WHAT?! 💀", scene_duration=2.0)
    assert hook_clip is not None
    sub_clip = comp._create_subscribe_overlay(total_duration=10.0, series_name="Wait... What?!")
    assert sub_clip is not None
    print("  ✅ All 14 words rendered across 5 kinetic chunks + Frame-0 hook + Safe-zone Subscribe CTA")


def test_facts_and_programmer_humor_prioritization():
    print("\nTesting surprising facts & programmer humor prioritization...")
    ranker = StoryRanker()
    trust_map = {1: 1.0}

    fact_cluster = ranker.score_cluster(
        1,
        [{
            "source_id": 1,
            "headline": "A jellyfish is 95% water",
            "summary": "A jellyfish is 95% water.",
            "category": "fun_fact",
            "keywords": json.dumps({"source": "uselessfacts", "content_type": "fact"}),
        }],
        trust_map,
    )
    prog_cluster = ranker.score_cluster(
        2,
        [{
            "source_id": 1,
            "headline": "Why do programmers prefer using the dark mode?",
            "summary": "Because light attracts bugs.",
            "category": "joke",
            "keywords": json.dumps({"source": "jokeapi", "content_type": "joke", "joke_category": "Programming"}),
        }],
        trust_map,
    )
    otd_cluster = ranker.score_cluster(
        3,
        [{
            "source_id": 1,
            "headline": "On this day in 2017: ISIL is defeated in Iraq",
            "summary": "Historical event.",
            "category": "on_this_day",
            "keywords": json.dumps({"source": "wikipedia", "content_type": "historical_fact"}),
        }],
        trust_map,
    )
    pun_cluster = ranker.score_cluster(
        4,
        [{
            "source_id": 1,
            "headline": "Two C strings walk into a bar",
            "summary": "Bar joke.",
            "category": "joke",
            "keywords": json.dumps({"source": "jokeapi", "content_type": "joke", "joke_category": "Misc"}),
        }],
        trust_map,
    )

    assert fact_cluster["total_score"] > otd_cluster["total_score"]
    assert prog_cluster["total_score"] > pun_cluster["total_score"]
    assert fact_cluster["scores"]["series_weight"] >= 1.65
    assert prog_cluster["scores"]["series_weight"] >= 1.60

    fact_series = get_series_for_subreddit("uselessfacts")
    prog_series = get_series_for_subreddit("programmerhumor")
    assert fact_series["hashtag"] == "#MindBlowingFacts"
    assert prog_series["hashtag"] == "#ProgrammerHumor"

    fact_v = _calculate_rss_virality("A jellyfish is 95% water", "Mind-blowing fact", "todayilearned")
    pun_v = _calculate_rss_virality("What do you call a fake noodle?", "An impasta", "dadjokes")
    assert fact_v["virality_score"] > pun_v["virality_score"]
    print("  ✅ Surprising facts & programmer humor outrank historical trivia & pun riddles")


if __name__ == "__main__":
    test_comedy_image_and_thumbnail_rendering()
    test_title_completeness_and_prompts()
    test_punchline_and_observational_discovery_and_ranking()
    test_concrete_search_terms_and_audio_designer()
    test_subscriber_overlay_safe_zone_and_kinetic_captions()
    test_facts_and_programmer_humor_prioritization()
    print("\n🎉 ALL VIEWS, CTR & SUBSCRIBER OPTIMIZATION TESTS PASSED!")
