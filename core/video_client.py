"""
core/video_client.py
────────────────────
Paid video generation client with Kling AI multi-account support.

Video generation REQUIRES a paid provider API key — there is intentionally
no free tier. Free models produce poor clips and give false hope.
Supported providers (pick one, add its key to .env):
  1. "veo"   (Google Veo 3.1 with GOOGLE_API_KEY — best quality, RECOMMENDED)
  2. "kling" (Kling AI — dual-account rotation w/ auto-failover)
  3. "krea"  (Krea AI universal video API)
  4. "fal"   (cheap ~$0.01-$0.02/clip — LTX-Video, Wan 2.1)
  5. "replicate" (cheap ~$0.01/clip — LTX-Video, SVD)

If no provider key is configured, generate() raises a clear error telling
the user which key to add — it never silently produces a fake clip.
"""

from __future__ import annotations

import base64
import json
import os
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml


def _load_dotenv():
    env_path = os.path.join(os.path.dirname(__file__), "..", ".env")
    if os.path.exists(env_path):
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    k, v = k.strip(), v.strip()
                    if k and v and k not in os.environ:
                        os.environ[k] = v


def _load_config():
    _load_dotenv()
    cfg_path = os.path.join(os.path.dirname(__file__), "..", "config.yaml")
    if os.path.exists(cfg_path):
        with open(cfg_path) as f:
            return yaml.safe_load(f) or {}
    return {}


def _truncate_prompt(prompt: str, max_chars: int = 1900) -> str:
    """Truncate long prompts safely at sentence/word boundaries."""
    if len(prompt) <= max_chars:
        return prompt
    truncated = prompt[:max_chars]
    last_period = truncated.rfind(". ")
    if last_period > max_chars // 2:
        return truncated[:last_period + 1].strip()
    last_space = truncated.rfind(" ")
    if last_space > 0:
        return truncated[:last_space].strip()
    return truncated.strip()


class _MissingVideoKeyError(ValueError):
    """Raised when a paid video provider has no API key configured."""


# Shown to the user when NO paid video provider key is configured anywhere.
NO_VIDEO_KEY_MESSAGE = (
    "Video generation needs a paid API key — free models make poor clips, "
    "so this project has no free video path by design. "
    "Add ONE of these to .env (KLING_API_KEY_1 or KREA_API_KEY work today): "
    "GOOGLE_API_KEY (Veo) | KLING_API_KEY_1 (Kling) | KREA_API_KEY (Krea) | "
    "FAL_KEY (fal.ai) | REPLICATE_API_TOKEN (Replicate). "
    "See .env.example → VIDEO GENERATION."
)


class VideoClient:
    """
    Paid video generation client.
    Supports Veo (Google), Kling AI (2-account rotation), Krea, Fal, Replicate.
    Requires a provider API key — raises a clear error if none is configured.
    """

    def __init__(self, provider: Optional[str] = None, model: Optional[str] = None):
        _load_dotenv()
        cfg = _load_config()
        vcfg = cfg.get("video", {})
        self.provider = provider or vcfg.get("provider", "kling")
        self.model = model or vcfg.get("model", "kling-v1")
        self.default_duration = vcfg.get("default_duration_seconds", 5)
        self.default_aspect = vcfg.get("default_aspect_ratio", "9:16")
        self.max_retries = vcfg.get("max_retries", 3)

    def generate(
        self,
        prompt: str,
        output_path: str | Path,
        *,
        duration_seconds: Optional[int] = None,
        aspect_ratio: Optional[str] = None,
        reference_image_path: Optional[str] = None,
        negative_prompt: str = "morphing, distorted limbs, extra characters, text, watermark, logo, blurry",
    ) -> str:
        """
        Generate a video clip using the selected backend with automatic fallback.
        Returns the path to the saved .mp4 file.
        """
        duration = duration_seconds or self.default_duration
        aspect = aspect_ratio or self.default_aspect
        out_file = Path(output_path)
        out_file.parent.mkdir(parents=True, exist_ok=True)

        print(f"[VideoClient] Requesting video ({self.provider}:{self.model}) -> {out_file.name}")
        provider_dispatch = {
            "veo": lambda: self._generate_veo(prompt, out_file, duration, aspect, negative_prompt, reference_image_path),
            "kling": lambda: self._generate_kling(prompt, out_file, duration, aspect, reference_image_path),
            "krea": lambda: self._generate_krea(prompt, out_file, duration, aspect, reference_image_path, negative_prompt),
            "fal": lambda: self._generate_fal(prompt, out_file, duration, aspect, reference_image_path),
            "replicate": lambda: self._generate_replicate(prompt, out_file, duration, reference_image_path),
        }
        if self.provider not in provider_dispatch:
            raise ValueError(
                f"Unknown video provider '{self.provider}'. "
                "Set video.provider to one of: veo | kling | krea | fal | replicate."
            )

        errors: List[str] = []
        try:
            return provider_dispatch[self.provider]()
        except Exception as err:
            print(f"[VideoClient] Generation with {self.provider} failed: {err}")
            errors.append(f"{self.provider}: {err}")

        # Paid fallback cascade: kling → krea → veo → fal → replicate
        # (skips the originally-tried provider; never falls back to free/mock)
        for name in ("kling", "krea", "veo", "fal", "replicate"):
            if name == self.provider:
                continue
            try:
                print(f"[VideoClient] Trying {name} as fallback…")
                return provider_dispatch[name]()
            except _MissingVideoKeyError as miss_err:
                print(f"[VideoClient] {name}: {str(miss_err)[:200]}")
                errors.append(f"{name}: {miss_err}")
                continue
            except Exception as fb_err:
                print(f"[VideoClient] {name} fallback note: {str(fb_err)[:200]}")
                errors.append(f"{name}: {fb_err}")
                continue

        key_hints = {
            "veo": "GOOGLE_API_KEY",
            "kling": "KLING_API_KEY_1",
            "krea": "KREA_API_KEY",
            "fal": "FAL_KEY",
            "replicate": "REPLICATE_API_TOKEN",
        }
        primary_key = key_hints.get(self.provider, "GOOGLE_API_KEY")
        raise RuntimeError(
            f"No working paid video provider (primary '{self.provider}' / {primary_key} failed). "
            "Configure or top up a paid video key in .env "
            "(GOOGLE_API_KEY, KLING_API_KEY_1, KREA_API_KEY, FAL_KEY, or REPLICATE_API_TOKEN — "
            f"see .env.example → VIDEO GENERATION). Details: {' | '.join(errors)}"
        )

    # ─────────────────────────────────────────────────────────
    # 1. Kling AI (dual-account auto-failover, paid API)
    # ─────────────────────────────────────────────────────────

    def _generate_kling(
        self,
        prompt: str,
        output_path: Path,
        duration: int,
        aspect: str = "9:16",
        reference_image_path: Optional[str] = None,
    ) -> str:
        """
        Kling AI API integration with automatic 2-Account failover.
        Paid API — supports Image-to-Video (I2V) and Text-to-Video (T2V).
        """
        _load_dotenv()
        accounts = self._get_kling_accounts()

        if not accounts:
            raise _MissingVideoKeyError(
                "No Kling AI credentials configured. Set KLING_API_KEY_1 in .env."
            )

        # Clean prompt for Kling (declarative sentences, 80-150 words)
        clean_prompt = _truncate_prompt(prompt, max_chars=800)
        # Kling duration is either "5" or "10"
        kling_duration = "10" if duration >= 8 else "5"
        kling_aspect = aspect if aspect in ("9:16", "16:9", "1:1") else "9:16"

        # Resolve starting image if available for I2V
        ref_img = None
        if reference_image_path and Path(reference_image_path).exists() and Path(reference_image_path).stat().st_size > 1000:
            ref_img = str(reference_image_path)
        else:
            candidate = output_path.parent.parent / "storyboards" / f"{output_path.stem}_frame.png"
            if candidate.exists() and candidate.stat().st_size > 1000:
                ref_img = str(candidate)

        last_error = None
        for acc_idx, acc_token in enumerate(accounts, start=1):
            print(f"[VideoClient] Attempting Kling AI generation with Account {acc_idx}…")
            try:
                video_url = self._call_kling_api(acc_token, clean_prompt, kling_duration, kling_aspect, ref_img)
                if video_url:
                    # Download video
                    import urllib.request
                    urllib.request.urlretrieve(video_url, str(output_path))
                    print(f"[VideoClient] ✅ Kling AI Video Saved via Account {acc_idx}: {output_path.name}")
                    return str(output_path)
            except Exception as e:
                err_str = str(e)
                print(f"[VideoClient] ⚠️ Kling Account {acc_idx} failed: {err_str[:200]}")
                last_error = e
                # Continue loop to next account (automatic failover!)

        raise RuntimeError(f"All configured Kling AI accounts failed. Last error: {last_error}")

    def _get_kling_accounts(self) -> List[str]:
        """Collect authentication tokens for Account 1 and Account 2."""
        _load_dotenv()
        tokens = []

        # Account 1
        tok1 = self._resolve_kling_token(
            os.getenv("KLING_ACCESS_KEY_1") or os.getenv("KLING_ACCESS_KEY"),
            os.getenv("KLING_SECRET_KEY_1") or os.getenv("KLING_SECRET_KEY"),
            os.getenv("KLING_API_KEY_1") or os.getenv("KLING_API_KEY"),
        )
        if tok1:
            tokens.append(tok1)

        # Account 2
        tok2 = self._resolve_kling_token(
            os.getenv("KLING_ACCESS_KEY_2"),
            os.getenv("KLING_SECRET_KEY_2"),
            os.getenv("KLING_API_KEY_2"),
        )
        if tok2:
            tokens.append(tok2)

        return tokens

    def _resolve_kling_token(self, ak: Optional[str], sk: Optional[str], api_key: Optional[str]) -> Optional[str]:
        """Generate JWT Bearer token or return raw API key."""
        if api_key and not api_key.startswith("your_"):
            return api_key.strip()
        if ak and sk and not ak.startswith("your_") and not sk.startswith("your_"):
            try:
                import jwt
                headers = {"alg": "HS256", "typ": "JWT"}
                now = int(time.time())
                payload = {
                    "iss": ak.strip(),
                    "exp": now + 1800,
                    "nbf": now - 5,
                }
                return jwt.encode(payload, sk.strip(), headers=headers)
            except Exception as e:
                print(f"[VideoClient] Error generating Kling JWT token: {e}")
                return None
        return None

    def _call_kling_api(
        self,
        token: str,
        prompt: str,
        duration: str,
        aspect: str,
        image_path: Optional[str] = None,
    ) -> str:
        """Submit job to Kling API and poll until complete."""
        base_url = "https://api.klingai.com/v1"
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "AIVideoPipeline/1.0",
        }

        kling_model = self.model if self.model in ("kling-v2-6", "kling-v3", "kling-v1-6") else "kling-v2-6"

        # 1. Choose endpoint (Image-to-Video vs Text-to-Video)
        if image_path and Path(image_path).exists():
            endpoint = "/videos/image2video"
            img_b64 = base64.b64encode(Path(image_path).read_bytes()).decode("utf-8")
            payload = {
                "model_name": kling_model,
                "image": img_b64,
                "prompt": prompt,
                "cfg_scale": 0.5,
                "mode": "std",
                "duration": duration,
            }
        else:
            endpoint = "/videos/text2video"
            payload = {
                "model_name": kling_model,
                "prompt": prompt,
                "aspect_ratio": aspect,
                "cfg_scale": 0.5,
                "mode": "std",
                "duration": duration,
            }

        # 2. Submit task
        req = urllib.request.Request(
            f"{base_url}{endpoint}",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            try:
                err_body = json.loads(e.read().decode("utf-8"))
                msg = err_body.get("message") or err_body
            except Exception:
                msg = str(e)
            raise RuntimeError(f"Kling API error ({e.code}): {msg}")

        if data.get("code") != 0:
            raise RuntimeError(f"Kling API submission rejected: {data.get('message', data)}")

        task_id = data.get("data", {}).get("task_id")
        if not task_id:
            raise RuntimeError(f"No task_id in Kling response: {data}")

        print(f"[VideoClient] Kling task submitted ({task_id}), waiting for render…")

        # 3. Poll task status
        poll_url = f"{base_url}{endpoint}/{task_id}"
        max_polls = 60  # 10 minutes max
        for poll in range(max_polls):
            time.sleep(8)
            poll_req = urllib.request.Request(poll_url, headers=headers, method="GET")
            with urllib.request.urlopen(poll_req, timeout=30) as poll_resp:
                poll_data = json.loads(poll_resp.read().decode("utf-8"))

            t_data = poll_data.get("data", {})
            status = t_data.get("task_status")

            if status == "succeed":
                videos = t_data.get("task_result", {}).get("videos", [])
                if videos and "url" in videos[0]:
                    return videos[0]["url"]
                raise RuntimeError("Kling task succeeded but returned no video URL")

            elif status == "failed":
                reason = t_data.get("task_status_msg", "Unknown error")
                raise RuntimeError(f"Kling task failed: {reason}")

            if (poll + 1) % 3 == 0:
                print(f"[VideoClient] Kling render in progress… ({(poll + 1) * 8}s elapsed)")

        raise TimeoutError(f"Kling task timed out after {max_polls * 8} seconds.")

    # ─────────────────────────────────────────────────────────
    # 2. Google Veo 3.1 (paid API — best quality, RECOMMENDED)
    # ─────────────────────────────────────────────────────────

    def _generate_veo(
        self,
        prompt: str,
        output_path: Path,
        duration: int,
        aspect_ratio: str,
        negative_prompt: str,
        reference_image_path: Optional[str] = None,
    ) -> str:
        """Google Gemini Omni Flash video via Interactions API (Veo is dead on API keys).

        Sends the scene prompt (+ optional keyframe image) to
        gemini-omni-1.2-flash, which returns an mp4 with native audio.
        Duration 3–15s (clamped to scene length), aspect 9:16/16:9.
        """
        from google import genai as google_genai  # type: ignore

        _load_dotenv()
        api_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise _MissingVideoKeyError(
                "GOOGLE_API_KEY not found. Add it to .env to use Gemini Omni video "
                "(get one at https://aistudio.google.com/apikey)."
            )

        client = google_genai.Client(api_key=api_key)
        # Fail fast on 429 (quota 0 returns Retry-After: ~11h which otherwise blocks interactions.create)
        try:
            from google.genai._gaos.utils.retries import RetryConfig  # type: ignore
            client.interactions.sdk_configuration.retry_config = RetryConfig(
                strategy="none", backoff=None, retry_connection_errors=False
            )
        except Exception:
            pass
        prompt_text = _truncate_prompt(prompt, max_chars=1900)
        omni_aspect = aspect_ratio if aspect_ratio in ("9:16", "16:9") else "9:16"
        omni_duration = f"{max(3, min(15, duration))}s"

        model = "gemini-omni-1.2-flash"
        if self.model and "omni" in self.model:
            model = self.model

        # Optional first-frame conditioning (reads image bytes, never paths)
        content: Any = prompt_text
        if reference_image_path:
            ref = Path(reference_image_path)
            if ref.exists() and ref.stat().st_size > 1000:
                import base64 as _b64
                import mimetypes as _mt
                mime = _mt.guess_type(str(ref))[0] or "image/png"
                content = [
                    {"type": "image", "data": _b64.b64encode(ref.read_bytes()).decode(), "mime_type": mime},
                    {"type": "text", "text": prompt_text},
                ]

        print(f"[VideoClient] Submitting Omni job ({model}, {omni_duration}, {omni_aspect}): {output_path.name}…")
        try:
            interaction = client.interactions.create(
                model=model,
                input=content,
                response_format={
                    "type": "video",
                    "aspect_ratio": omni_aspect,
                    "duration": omni_duration,
                    "resolution": "1080p",
                },
                timeout=600.0,
            )
        except Exception as e:
            err = str(e)
            if "429" in err or "RATE_LIMIT" in err.upper() or "limit: 0" in err:
                raise _MissingVideoKeyError(
                    "Gemini Omni video quota is 0 on GOOGLE_API_KEY's free tier "
                    "(limit: 0 requests/day — upgrade at https://ai.dev/rate-limit, "
                    "or add KLING_API_KEY_1 / KREA_API_KEY / FAL_KEY)."
                ) from e
            raise RuntimeError(f"Omni request failed: {err[:300]}")

        video = getattr(interaction, "output_video", None)
        data = getattr(video, "data", None) if video else None
        if not data:
            raise RuntimeError(f"Omni returned no video data (status: {getattr(interaction, 'status', '?')})")

        import base64 as _b64mod
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(_b64mod.b64decode(data))
        print(f"[VideoClient] ✅ Omni Video Saved: {output_path} ({len(data) // 1024}KB b64)")
        return str(output_path)

    # ─────────────────────────────────────────────────────────
    # 3. fal.ai (cheap paid — LTX-Video / Wan 2.1)
    # ─────────────────────────────────────────────────────────

    def _generate_fal(
        self,
        prompt: str,
        output_path: Path,
        duration: int,
        aspect_ratio: str,
        reference_image_path: Optional[str] = None,
    ) -> str:
        """fal.ai API — LTX-Video (~$0.01) or Wan 2.1 (~$0.02)"""
        _load_dotenv()
        fal_key = os.getenv("FAL_KEY") or os.getenv("FAL_API_KEY")
        if not fal_key:
            raise _MissingVideoKeyError(
                "FAL_KEY not found. Add it to .env to use fal.ai (https://fal.ai)."
            )

        try:
            import fal_client  # type: ignore
        except ImportError:
            raise ImportError("fal-client not installed (pip install fal-client).")

        model_id = self.model if "fal-ai" in self.model else "fal-ai/wan/v2.1/1.3b"
        print(f"[VideoClient] Calling fal.ai model: {model_id}…")

        arguments = {
            "prompt": prompt,
            "duration": f"{duration}s",
            "aspect_ratio": aspect_ratio,
        }

        if reference_image_path and Path(reference_image_path).exists():
            image_url = fal_client.upload_file(reference_image_path)
            arguments["image_url"] = image_url

        result = fal_client.subscribe(model_id, arguments=arguments)
        video_url = result.get("video", {}).get("url")

        if not video_url:
            raise RuntimeError(f"No video URL in fal response: {result}")

        import urllib.request
        urllib.request.urlretrieve(video_url, str(output_path))
        print(f"[VideoClient] ✅ fal.ai Video Saved: {output_path}")
        return str(output_path)

    # ─────────────────────────────────────────────────────────
    # 4. Replicate (cheap paid — LTX-Video / SVD)
    # ─────────────────────────────────────────────────────────

    def _generate_replicate(
        self,
        prompt: str,
        output_path: Path,
        duration: int,
        reference_image_path: Optional[str] = None,
    ) -> str:
        """Replicate API — LTX-Video (~$0.01) or SVD (~$0.008)"""
        _load_dotenv()
        rep_token = os.getenv("REPLICATE_API_TOKEN")
        if not rep_token:
            raise _MissingVideoKeyError(
                "REPLICATE_API_TOKEN not found. Add it to .env to use Replicate."
            )

        try:
            import replicate  # type: ignore
        except ImportError:
            raise ImportError("replicate not installed (pip install replicate).")

        model_id = self.model if "/" in self.model else "lightricks/ltx-video"
        print(f"[VideoClient] Calling Replicate: {model_id}…")

        inputs = {"prompt": prompt}
        if reference_image_path and Path(reference_image_path).exists():
            inputs["image"] = open(reference_image_path, "rb")

        output = replicate.run(model_id, input=inputs)
        video_url = output if isinstance(output, str) else str(output)

        import urllib.request
        urllib.request.urlretrieve(video_url, str(output_path))
        print(f"[VideoClient] ✅ Replicate Video Saved: {output_path}")
        return str(output_path)

    # ─────────────────────────────────────────────────────────
    # 6. Krea AI (Universal Video Generation API)
    # ─────────────────────────────────────────────────────────

    def _generate_krea(
        self,
        prompt: str,
        output_path: Path,
        duration: int,
        aspect: str = "16:9",
        reference_image_path: Optional[str] = None,
        negative_prompt: str = "",
    ) -> str:
        """
        Krea AI API integration (https://docs.krea.ai).
        Uses KREA_API_KEY or KREA_API_TOKEN environment variable.
        Supports async video generation with polling.
        """
        _load_dotenv()
        api_key = os.getenv("KREA_API_KEY") or os.getenv("KREA_API_TOKEN")
        if not api_key:
            raise _MissingVideoKeyError(
                "KREA_API_KEY not found. Add it to .env to use Krea AI "
                "(https://krea.ai/settings/api-tokens)."
            )

        clean_prompt = _truncate_prompt(prompt, max_chars=1000)
        krea_aspect = aspect if aspect in ("16:9", "9:16", "1:1") else "16:9"
        krea_duration = min(max(duration, 4), 10)

        headers = {
            "Authorization": f"Bearer {api_key.strip()}",
            "Content-Type": "application/json",
            "User-Agent": "CineStorm-AI-Film-Studio/2.0",
        }

        # Krea uses model-specific endpoints: https://api.krea.ai/generate/video/{provider}/{model}
        model_mapping = {
            "seedance-2": "bytedance/seedance-2",
            "seedance-2-5": "bytedance/seedance-2-5",
            "kling-3.0": "kling/kling-3.0",
            "kling": "kling/kling-3.0",
            "veo-3.1": "bytedance/seedance-2",
            "default": "bytedance/seedance-2",
        }
        endpoint_model = model_mapping.get(self.model, "bytedance/seedance-2")
        target_url = f"https://api.krea.ai/generate/video/{endpoint_model}"

        payload: Dict[str, Any] = {
            "prompt": clean_prompt,
            "aspect_ratio": krea_aspect,
            "duration": krea_duration,
        }
        # NOTE: this endpoint rejects unknown keys — negative prompt stays
        # in the main prompt text only, never as a separate field.

        # Image-to-Video if reference frame exists
        if reference_image_path and Path(reference_image_path).exists() and Path(reference_image_path).stat().st_size > 1000:
            import base64
            with open(reference_image_path, "rb") as f:
                img_b64 = base64.b64encode(f.read()).decode("utf-8")
            payload["start_image"] = f"data:image/png;base64,{img_b64}"

        print(f"[VideoClient] Dispatching to Krea AI ({target_url})…")
        
        import json
        import urllib.request
        import time

        try:
            req = urllib.request.Request(
                target_url,
                data=json.dumps(payload).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=45) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as http_err:
            err_body = http_err.read().decode("utf-8", errors="ignore")
            if http_err.code == 402:
                raise RuntimeError(
                    f"Krea API Key authenticated, but API credit balance is $0.00: {err_body} "
                    "(Note: Krea API balance is separate from web app compute balance; top up at https://krea.ai/settings/api-tokens)"
                )
            raise RuntimeError(f"Krea API HTTP {http_err.code} error: {err_body}")

        task_id = data.get("task_id") or data.get("id") or data.get("job_id")
        if not task_id and data.get("video_url"):
            urllib.request.urlretrieve(data["video_url"], str(output_path))
            print(f"[VideoClient] ✅ Krea AI Video Saved directly: {output_path.name}")
            return str(output_path)

        if not task_id:
            raise RuntimeError(f"Krea AI response missing task_id: {data}")

        print(f"[VideoClient] Polling Krea task {task_id}…")
        poll_url = f"https://api.krea.ai/tasks/{task_id}"
        max_polls = 60
        for attempt in range(max_polls):
            time.sleep(5)
            try:
                poll_req = urllib.request.Request(poll_url, headers=headers)
                with urllib.request.urlopen(poll_req, timeout=20) as poll_resp:
                    poll_data = json.loads(poll_resp.read().decode("utf-8"))

                status = str(poll_data.get("status", "")).lower()
                if status in ("completed", "succeeded", "success", "done"):
                    video_url = poll_data.get("video_url") or poll_data.get("output", {}).get("video_url")
                    if video_url:
                        urllib.request.urlretrieve(video_url, str(output_path))
                        print(f"[VideoClient] ✅ Krea AI Video Saved: {output_path.name}")
                        return str(output_path)
                elif status in ("failed", "error"):
                    raise RuntimeError(f"Krea AI task failed: {poll_data.get('error') or poll_data}")
            except Exception as e:
                if "failed" in str(e).lower() or attempt == max_polls - 1:
                    raise
                print(f"[VideoClient] (Poll attempt {attempt + 1}/{max_polls}) waiting for Krea video render…")

        raise TimeoutError(f"Krea AI video generation timed out after {max_polls * 5} seconds.")
