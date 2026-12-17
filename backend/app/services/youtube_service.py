import asyncio
import http.cookiejar
import logging
import os
import re

import httpx
import requests
from youtube_transcript_api import (
    NoTranscriptFound,
    TranscriptsDisabled,
    VideoUnavailable,
    YouTubeTranscriptApi,
)

from app.errors import PublicError, log_failure
from app.limits import check_transcript_size
from app.services.ai_service import translate_text

logger = logging.getLogger(__name__)

def extract_video_id(url: str) -> str:
    """Extracts the video ID from various YouTube URL formats."""
    # Strip any tracking parameters from the URL before matching
    patterns = [
        r'(?:v=|v\/|vi\/|youtu\.be\/|embed\/|shorts\/)([a-zA-Z0-9_-]{11})',
        r'(?:https?:\/\/)?(?:www\.)?youtube\.com\/watch\?v=([a-zA-Z0-9_-]{11})',
        r'(?:https?:\/\/)?youtu\.be\/([a-zA-Z0-9_-]{11})'
    ]
    
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
            
    raise ValueError("Invalid YouTube URL")

def _fetch_transcript_sync(video_id: str):
    """Synchronous function to fetch transcript - runs in thread executor.
    
    Returns: (transcript_data, language_code) tuple.
    """
    # Securely load cookies from environment variable
    cookies_str = os.environ.get("YOUTUBE_COOKIES")
    session = requests.Session()
    
    if cookies_str:
        try:
            # Manually parse Netscape/Mozilla cookie format for higher robustness
            jar = http.cookiejar.CookieJar()
            
            # Clean up: remove surrounding quotes if any, and handle literal '\n'
            clean_cookies = cookies_str.strip().strip('"').strip("'")
            clean_cookies = clean_cookies.replace('\\n', '\n')
            
            count = 0
            for line in clean_cookies.splitlines():
                line = line.strip()
                # Skip comments and empty lines
                if not line or line.startswith('#'):
                    continue
                
                # Netscape format is ideally tab-separated, but Render/Vercel
                # might convert tabs to spaces. We split on any whitespace up to 6 times.
                parts = line.split(None, 6)
                if len(parts) >= 7:
                    domain, _flag, path, secure, expiration, name, value = parts[:7]
                    
                    try:
                        expires = int(expiration) if expiration.isdigit() else None
                        cookie = http.cookiejar.Cookie(
                            version=0, name=name, value=value,
                            port=None, port_specified=False,
                            domain=domain, domain_specified=True, 
                            domain_initial_dot=domain.startswith('.'),
                            path=path, path_specified=True,
                            secure=secure.upper() == 'TRUE',
                            expires=expires,
                            discard=False, comment=None, comment_url=None, 
                            rest={}, rfc2109=False
                        )
                        jar.set_cookie(cookie)
                        count += 1
                    except (ValueError, OverflowError) as exc:
                        log_failure("Parsing YouTube cookie", exc)
                        continue
            
            if count > 0:
                session.cookies = jar
                logger.info(f"Successfully loaded {count} YouTube cookies into request session.")
            else:
                logger.warning("No valid cookies found in YOUTUBE_COOKIES string.")
                
        except (ValueError, TypeError) as exc:
            log_failure("Parsing YouTube cookies", exc)


    try:
        # Standardize headers
        session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
            "Accept-Language": "en-US,en;q=0.9",
        })

        # Initialize API with our pre-authenticated session
        api = YouTubeTranscriptApi(http_client=session)
        transcript_list_obj = api.list(video_id)

        # Step 1: Try to get an English transcript directly
        try:
            transcript = transcript_list_obj.find_transcript(['en'])
            return transcript.fetch(), 'en'
        except NoTranscriptFound:
            logger.info("No manual English transcript")

        try:
            transcript = transcript_list_obj.find_generated_transcript(['en'])
            return transcript.fetch(), 'en'
        except NoTranscriptFound:
            logger.info("No generated English transcript")

        # Step 2: Try auto-generated transcript in any language → YouTube translate
        for transcript in transcript_list_obj:
            if transcript.is_generated and transcript.is_translatable:
                translated = transcript.translate('en')
                return translated.fetch(), 'en'

        # Step 3: Try manual transcript in any language → YouTube translate
        for transcript in transcript_list_obj:
            if not transcript.is_generated and transcript.is_translatable:
                translated = transcript.translate('en')
                return translated.fetch(), 'en'

        # Step 4: Any translatable transcript → YouTube translate
        for transcript in transcript_list_obj:
            if transcript.is_translatable:
                translated = transcript.translate('en')
                return translated.fetch(), 'en'

        # Step 5: Fetch any available transcript raw (non-translatable, e.g. Hindi auto-gen)
        # → will be translated by Gemini AI in get_transcript
        for transcript in transcript_list_obj:
            lang_code = transcript.language_code
            return transcript.fetch(), lang_code

        # Truly nothing available
        raise NoTranscriptFound(video_id, ['en'], transcript_list_obj)
        
    finally:
        session.close()


async def get_transcript(url: str) -> dict:
    """
    Extracts transcript and metadata from a YouTube video.
    """
    try:
        video_id = extract_video_id(url)
    except ValueError:
        raise PublicError(400, "Invalid YouTube URL.") from None

    # Run synchronous YouTube API calls in a thread to avoid blocking the event loop
    try:
        transcript_list, lang_code = await asyncio.to_thread(_fetch_transcript_sync, video_id)
    except TranscriptsDisabled:
        raise PublicError(400, "Transcripts are disabled for this video.") from None
    except NoTranscriptFound:
        raise PublicError(400, "No transcript available for this video.") from None
    except VideoUnavailable:
        raise PublicError(404, "Video not found.") from None

    parts = []
    character_count = 0
    for segment in transcript_list:
        character_count += len(segment.text) + bool(parts)
        check_transcript_size(character_count)
        parts.append(segment.text)
    transcript_text = " ".join(parts)
    if not transcript_text.strip():
        raise PublicError(400, "No transcript available for this video.")

    # If transcript is not in English, translate using Gemini AI
    if lang_code != 'en':
        transcript_text = await translate_text(transcript_text, source_lang=lang_code, target_lang="English")
        check_transcript_size(len(transcript_text))
    
    # Calculate duration from the last segment
    last_segment = transcript_list[-1]
    duration_seconds = int(last_segment.start + last_segment.duration)
    minutes = duration_seconds // 60
    seconds = duration_seconds % 60
    duration_str = f"{minutes}:{seconds:02d}"

    # Fetch Title via OEmbed
    title = video_id # fallback
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(
                f"https://www.youtube.com/oembed?url=https://youtube.com/watch?v={video_id}&format=json"
            )
            if resp.status_code == 200:
                title = resp.json().get("title", video_id)
            else:
                logger.warning("YouTube title lookup returned HTTP %d", resp.status_code)
    except (httpx.HTTPError, ValueError, AttributeError) as exc:
        log_failure("YouTube title lookup", exc)

    return {
        "video_id": video_id,
        "title": title,
        "transcript_text": transcript_text,
        "duration": duration_str,
        "thumbnail_url": f"https://img.youtube.com/vi/{video_id}/maxresdefault.jpg"
    }
