import datetime
import json
import logging
import math
import mimetypes
import os
import random
import re
import sys
import time
from email.utils import parsedate_to_datetime

import cv2
import numpy as np
import pytesseract
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), '.env'))

logger = logging.getLogger(__name__)
gemini_attempt_logger = logging.getLogger('smartboard.gemini_ocr')

GEMINI_DEFAULT_MODEL = 'gemini-3.1-flash-lite'
GEMINI_REQUEST_TIMEOUT_LIMIT_MS = 45000
GEMINI_OVERALL_DEADLINE_SECONDS = 120
GEMINI_MAX_ATTEMPTS = 3
GEMINI_RETRY_AFTER_LIMIT_SECONDS = 30
GEMINI_DIAGNOSTIC_MESSAGE_MAX_LENGTH = 200

_GEMINI_ERROR_STATUSES = frozenset({
    'ABORTED',
    'ALREADY_EXISTS',
    'CANCELLED',
    'DATA_LOSS',
    'DEADLINE_EXCEEDED',
    'FAILED_PRECONDITION',
    'INTERNAL',
    'INVALID_ARGUMENT',
    'NOT_FOUND',
    'OK',
    'OUT_OF_RANGE',
    'PERMISSION_DENIED',
    'RESOURCE_EXHAUSTED',
    'UNAUTHENTICATED',
    'UNAVAILABLE',
    'UNKNOWN',
    'UNIMPLEMENTED',
})


def _sanitize_error(msg: str, key: str = None, max_length: int = None) -> str:
    """Redact common credentials, URLs, and binary payloads from a string."""
    if not msg:
        return 'Unknown error'
    msg = str(msg)
    sensitive_values = (
        key,
        os.environ.get('GEMINI_API_KEY'),
        os.environ.get('DEVICE_TOKEN'),
    )
    for value in sensitive_values:
        if value:
            msg = msg.replace(value, '[REDACTED]')
    msg = re.sub(
        r'(?i)\b(?:data:[^,\s]+;base64,)[A-Za-z0-9+/=_-]+',
        '[BINARY DATA REDACTED]',
        msg,
    )
    msg = re.sub(
        r'(?i)\b(?:authorization|proxy-authorization)\s*[:=]\s*'
        r'(?:bearer|basic|token)?\s*[^\s,;]+(?:\s+[^\s,;]+)?',
        'Authorization: [REDACTED]',
        msg,
    )
    msg = re.sub(
        r'(?i)\b(?:bearer|basic)\s+[^\s,;]+',
        '[CREDENTIAL REDACTED]',
        msg,
    )
    msg = re.sub(
        r'(?i)\b(api[_-]?key|x-goog-api-key|key|device[_-]?token|'
        r'access[_-]?token|refresh[_-]?token|client[_-]?secret|'
        r'password|credential|token)\b\s*[:=]\s*["\']?[^"\'\s,;&]+',
        r'\1=[REDACTED]',
        msg,
    )
    msg = re.sub(
        r'(?i)\bhttps?://[^\s<>"\']+',
        '[URL REDACTED]',
        msg,
    )
    msg = re.sub(r'AIza[0-9A-Za-z_-]{20,}', '[REDACTED]', msg)
    msg = re.sub(
        r'(?<![A-Za-z0-9+/=_-])[A-Za-z0-9+/]{64,}={0,2}'
        r'(?![A-Za-z0-9+/=_-])',
        '[BINARY DATA REDACTED]',
        msg,
    )
    if max_length is not None:
        msg = msg[:max_length]
    return msg


def _safe_error_status(exc: Exception):
    status = getattr(exc, 'status', None)
    if isinstance(status, str) and status.strip() in _GEMINI_ERROR_STATUSES:
        return status.strip()
    return None


def _safe_exception_class(exc: Exception) -> str:
    class_name = type(exc).__name__
    if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,63}', class_name):
        return class_name
    return 'Exception'


def _truncate_diagnostic_message(message: str) -> str:
    return message[:GEMINI_DIAGNOSTIC_MESSAGE_MAX_LENGTH]


def _safe_diagnostic_message() -> str:
    # Provider messages can echo request data; status fields are logged separately.
    return _truncate_diagnostic_message(
        'Provider error details were omitted for safety.'
    )


def run_ocr(image, psm=6, min_conf=0, filter='line'):
    tesseract_cmd = os.environ.get('TESSERACT_CMD')
    if tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
    start = time.time()
    words_dropped = 0
    lines_kept = 0
    lines_dropped = 0
    try:
        data = pytesseract.image_to_data(image, lang='eng', config='--oem 1 --psm %d' % psm, output_type=pytesseract.Output.DICT)
        # group by line: (block_num, par_num, line_num), ignoring conf -1 / empty text
        lines = {}
        order = []
        for i in range(len(data.get('text', []))):
            txt = (data['text'][i] or '').strip()
            try:
                conf = float(data['conf'][i])
            except (ValueError, TypeError):
                conf = -1.0
            if not txt or conf < 0:
                continue
            key = (data['block_num'][i], data['par_num'][i], data['line_num'][i])
            if key not in lines:
                lines[key] = []
                order.append(key)
            lines[key].append((txt, conf))
        kept_lines = []
        kept_confidences = []
        for key in order:
            words = lines[key]
            if filter == 'word':
                # word-level filtering, but preserve line structure
                kept_words = []
                for (t, c) in words:
                    if c < min_conf:
                        words_dropped += 1
                        continue
                    kept_words.append(t)
                    kept_confidences.append(c)
                if not kept_words:
                    lines_dropped += 1
                    continue
                lines_kept += 1
                kept_lines.append(' '.join(kept_words))
            else:
                # line-level filtering
                confs = [c for (t, c) in words]
                mean_conf = (sum(confs) / len(confs)) if confs else 0.0
                alnum_count = sum(1 for (t, c) in words if any(ch.isalnum() for ch in t))
                total_chars = sum(len(t) for (t, c) in words)
                alnum_ratio = (alnum_count / total_chars) if total_chars else 0.0
                drop = False
                if mean_conf < min_conf:
                    drop = True
                elif alnum_ratio < 0.5:
                    drop = True
                elif alnum_count < 3 and mean_conf < 60:
                    drop = True
                if drop:
                    lines_dropped += 1
                    words_dropped += len(words)
                    continue
                lines_kept += 1
                kept_confidences.extend(confs)
                kept_lines.append(' '.join(t for (t, c) in words))
        text = '\n'.join(kept_lines)
    except pytesseract.pytesseract.TesseractNotFoundError as exc:
        raise RuntimeError('Tesseract not found: %s' % exc)
    except Exception as exc:
        raise RuntimeError('OCR failed: %s' % exc)
    # confidence computed from the words that were kept
    avg_conf = (sum(kept_confidences) / len(kept_confidences)) if kept_confidences else None
    ms = int((time.time() - start) * 1000)
    return {
        'text': text,
        'confidence': avg_conf,
        'ms': ms,
        'words_dropped': words_dropped,
        'lines_kept': lines_kept,
        'lines_dropped': lines_dropped,
    }


GEMINI_PROMPT = (
    'Transcribe EXACTLY what is written on the whiteboard, character for character. '
    'Do not add, remove, reorder, simplify, or correct anything. Do not explain, label, '
    'or comment on the content. Do not fill in missing or smudged parts. '
    'Preserve the original order of equations and block-diagram elements, including '
    'the direction of every arrow. '
    'Use ASCII notation: "->" for arrows, "^" for superscripts, "_" for subscripts, '
    '"sqrt()" for square roots. Write subscripts immediately after the variable with '
    'no space (e.g., x[n], x_1, y_k). Write superscripts directly after the base or '
    'exponent (e.g., x^2, e^jw). Keep every variable name, symbol, and number exactly '
    'as written; do not normalize or rewrite them. '
    'If a symbol, number, subscript, superscript, or arrow is unreadable or ambiguous, '
    'write [unclear] and do not guess. Never replace an unclear mark with a plausible '
    'character. Output only the transcribed text, one line per equation or element, '
    'with no extra commentary.'
)


def _gemini_timeout_ms() -> int:
    """Resolve the Gemini request timeout in milliseconds.

    Reads GEMINI_OCR_TIMEOUT_MS from the environment. Falls back to a
    45 s default and hard maximum so a slow request cannot block a request
    thread indefinitely. The overall OCR deadline is enforced separately.
    """
    raw = os.environ.get(
        'GEMINI_OCR_TIMEOUT_MS', str(GEMINI_REQUEST_TIMEOUT_LIMIT_MS)
    )
    try:
        value = int(raw)
    except (TypeError, ValueError):
        value = GEMINI_REQUEST_TIMEOUT_LIMIT_MS
    if value <= 0:
        value = GEMINI_REQUEST_TIMEOUT_LIMIT_MS
    return min(value, GEMINI_REQUEST_TIMEOUT_LIMIT_MS)


def _is_timeout(exc: Exception) -> bool:
    if isinstance(exc, TimeoutError):
        return True
    for module_name in ('httpx', 'httpx2'):
        try:
            module = __import__(module_name)
        except ImportError:
            continue
        timeout_exception = getattr(module, 'TimeoutException', None)
        if timeout_exception and isinstance(exc, timeout_exception):
            return True
    return False


def _is_transient_transport_error(exc: Exception) -> bool:
    if isinstance(exc, (TimeoutError, ConnectionError)):
        return True
    for module_name in ('httpx', 'httpx2'):
        try:
            module = __import__(module_name)
        except ImportError:
            continue
        transport_error = getattr(module, 'TransportError', None)
        if transport_error and isinstance(exc, transport_error):
            return True
    return False


def _http_status_code(exc: Exception):
    response = getattr(exc, 'response', None)
    for candidate in (
        getattr(exc, 'code', None),
        getattr(response, 'status_code', None),
    ):
        try:
            return int(candidate)
        except (TypeError, ValueError):
            continue
    return None


def _quota_metadata_strings(value):
    relevant_keys = {
        'description', 'limit', 'metric', 'quota', 'quotaid', 'quotametric',
        'reason', 'subject',
    }
    if isinstance(value, dict):
        for key, child in value.items():
            normalized_key = str(key).lower().replace('_', '')
            if normalized_key in relevant_keys and isinstance(child, str):
                yield child
            if isinstance(child, (dict, list)):
                yield from _quota_metadata_strings(child)
    elif isinstance(value, list):
        for child in value:
            if isinstance(child, (dict, list)):
                yield from _quota_metadata_strings(child)


def _is_per_minute_rate_limit(exc: Exception) -> bool:
    if _http_status_code(exc) != 429:
        return False
    details = getattr(exc, 'details', None)
    return any(
        'perminute' in re.sub(r'[^a-z0-9]', '', value.lower())
        for value in _quota_metadata_strings(details)
    )


def _is_retryable_gemini_error(exc: Exception) -> bool:
    status_code = _http_status_code(exc)
    if status_code == 429:
        return _is_per_minute_rate_limit(exc)
    if status_code == 408 or (
        status_code is not None and 500 <= status_code <= 599
    ):
        return True
    return _is_transient_transport_error(exc)


def _retry_after_seconds(exc: Exception):
    response = getattr(exc, 'response', None)
    headers = getattr(response, 'headers', None)
    if not headers:
        return None
    raw_value = None
    try:
        raw_value = headers.get('Retry-After')
        if raw_value is None:
            raw_value = next(
                (
                    value for key, value in headers.items()
                    if str(key).lower() == 'retry-after'
                ),
                None,
            )
    except (AttributeError, TypeError):
        return None
    if raw_value is None:
        return None
    try:
        seconds = float(raw_value)
        return seconds if math.isfinite(seconds) else None
    except (TypeError, ValueError):
        try:
            retry_at = parsedate_to_datetime(str(raw_value))
        except (TypeError, ValueError, OverflowError):
            return None
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=datetime.timezone.utc)
        return (retry_at - datetime.datetime.now(datetime.timezone.utc)).total_seconds()


def _retry_delay(attempt: int, exc: Exception, remaining_seconds: float) -> float:
    backoff_seconds = min(2 ** (attempt - 1), 2)
    retry_after = _retry_after_seconds(exc)
    if retry_after is not None:
        backoff_seconds = max(backoff_seconds, retry_after)
    delay = min(
        backoff_seconds + random.uniform(0, 0.25),
        GEMINI_RETRY_AFTER_LIMIT_SECONDS,
    )
    return min(max(delay, 0), max(remaining_seconds, 0))


def _metadata_value(metadata, name):
    if isinstance(metadata, dict):
        return metadata.get(name)
    return getattr(metadata, name, None)


def _response_text(response) -> str:
    try:
        text = getattr(response, 'text', None)
    except (AttributeError, IndexError, TypeError, ValueError):
        text = None
    if text:
        return str(text).strip()
    try:
        candidates = getattr(response, 'candidates', None) or []
        parts = getattr(candidates[0].content, 'parts', None) or []
        for part in parts:
            part_text = getattr(part, 'text', None)
            if part_text:
                return str(part_text).strip()
    except (AttributeError, IndexError, TypeError):
        return ''
    return ''


def _finish_reason(response):
    try:
        candidates = getattr(response, 'candidates', None) or []
        reason = getattr(candidates[0], 'finish_reason', None)
    except (AttributeError, IndexError, TypeError):
        return None
    if reason is None:
        return None
    return str(getattr(reason, 'name', None) or getattr(reason, 'value', reason))


def _emit_gemini_attempt(fields, level=logging.INFO):
    log_entry = {
        'timestamp': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        **fields,
    }
    try:
        gemini_attempt_logger.log(
            level,
            json.dumps(log_entry, sort_keys=True, separators=(',', ':')),
        )
    except Exception as exc:
        # OCR must continue if a custom log handler fails.
        try:
            sys.stderr.write(
                'Gemini OCR attempt logging failed: %s\n' % type(exc).__name__
            )
        except Exception:
            # No logging sink remains; preserve the OCR result.
            return


def _failure_reason(exc: Exception, api_key: str) -> str:
    status = _safe_error_status(exc)
    if status:
        return status
    if _is_timeout(exc):
        return 'timeout'
    if _is_transient_transport_error(exc):
        return 'transport_error'
    return _safe_exception_class(exc)


def _retry_reason(exc: Exception) -> str:
    status_code = _http_status_code(exc)
    if status_code == 429 and _is_per_minute_rate_limit(exc):
        return 'per_minute_rate_limit'
    if status_code == 408 or (
        status_code is not None and 500 <= status_code <= 599
    ):
        return 'transient_http_status'
    if _is_timeout(exc):
        return 'timeout'
    if _is_transient_transport_error(exc):
        return 'transient_transport'
    return 'not_retryable'


def run_gemini_ocr(image_path, model=None, capture_id=None):
    """Run OCR with one configured model and bounded, application-managed retries.

    ``model`` remains accepted for call compatibility, but model selection is
    controlled only by GEMINI_OCR_MODEL.
    """
    api_key = os.environ.get('GEMINI_API_KEY')
    if not api_key:
        raise RuntimeError('GEMINI_API_KEY is not configured in backend environment.')
    if not image_path or not os.path.exists(image_path):
        raise FileNotFoundError('Image file not found: %s' % image_path)
    try:
        with open(image_path, 'rb') as f:
            image_bytes = f.read()
    except OSError as exc:
        raise RuntimeError('Could not read image: %s' % exc)
    if not image_bytes:
        raise ValueError('Image file is empty.')

    mime_type = mimetypes.guess_type(image_path)[0] or 'image/png'
    if not mime_type.startswith('image/'):
        raise ValueError('Unsupported image type: %s' % mime_type)

    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise ImportError('google-genai SDK is not available: %s' % exc)

    configured_model = _sanitize_error(
        os.environ.get('GEMINI_OCR_MODEL', GEMINI_DEFAULT_MODEL).strip()
        or GEMINI_DEFAULT_MODEL,
        api_key,
    ).strip() or GEMINI_DEFAULT_MODEL
    timeout_limit_ms = _gemini_timeout_ms()
    start_time = time.monotonic()
    deadline = start_time + GEMINI_OVERALL_DEADLINE_SECONDS

    for attempt in range(1, GEMINI_MAX_ATTEMPTS + 1):
        remaining_seconds = deadline - time.monotonic()
        if remaining_seconds <= 0:
            _emit_gemini_attempt({
                'event': 'gemini_ocr_attempt',
                'capture_id': str(capture_id) if capture_id is not None else None,
                'model': configured_model,
                'attempt': attempt,
                'max_attempts': GEMINI_MAX_ATTEMPTS,
                'outcome': 'deadline_exceeded',
                'duration_ms': int((time.monotonic() - start_time) * 1000),
            }, level=logging.WARNING)
            raise RuntimeError(
                'Gemini OCR exceeded the %d-second overall deadline.'
                % GEMINI_OVERALL_DEADLINE_SECONDS
            )

        request_timeout_ms = min(
            timeout_limit_ms,
            max(1, int(remaining_seconds * 1000)),
        )
        attempt_start = time.monotonic()
        failure_message = None
        try:
            with genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(
                    timeout=request_timeout_ms,
                    retry_options=types.HttpRetryOptions(attempts=1),
                ),
            ) as client:
                response = client.models.generate_content(
                    model=configured_model,
                    contents=[
                        types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
                        GEMINI_PROMPT,
                    ],
                    config=types.GenerateContentConfig(
                        temperature=0.0,
                        automatic_continuation=False,
                    ),
                )
        except Exception as exc:
            duration_ms = int((time.monotonic() - attempt_start) * 1000)
            status_code = _http_status_code(exc)
            retryable = _is_retryable_gemini_error(exc)
            remaining_seconds = deadline - time.monotonic()
            delay_seconds = None
            can_retry = retryable and attempt < GEMINI_MAX_ATTEMPTS
            if can_retry and remaining_seconds > 0:
                delay_seconds = _retry_delay(
                    attempt, exc, remaining_seconds
                )
                can_retry = delay_seconds < remaining_seconds
            deadline_exhausted = retryable and (
                remaining_seconds <= 0
                or (
                    delay_seconds is not None
                    and delay_seconds >= remaining_seconds
                )
            )
            _emit_gemini_attempt({
                'event': 'gemini_ocr_attempt',
                'capture_id': str(capture_id) if capture_id is not None else None,
                'model': configured_model,
                'attempt': attempt,
                'max_attempts': GEMINI_MAX_ATTEMPTS,
                'outcome': 'retry_scheduled' if can_retry else (
                    'deadline_exceeded' if deadline_exhausted
                    else 'failed'
                ),
                'duration_ms': duration_ms,
                'timeout_ms': request_timeout_ms,
                'http_status': status_code,
                'exception_class': _safe_exception_class(exc),
                'error_status': _safe_error_status(exc),
                'error_message': _safe_diagnostic_message(),
                'retryable': retryable,
                'retry_reason': _retry_reason(exc),
                'retry_delay_ms': (
                    int(delay_seconds * 1000) if can_retry else None
                ),
            }, level=logging.WARNING)
            if can_retry:
                time.sleep(delay_seconds)
                continue
            if deadline_exhausted:
                failure_message = (
                    'Gemini OCR could not complete within the %d-second overall deadline.'
                    % GEMINI_OVERALL_DEADLINE_SECONDS
                )
            elif _is_timeout(exc):
                failure_message = (
                    'Gemini OCR request timed out after %d attempt(s).' % attempt
                )
            else:
                failure_message = 'Gemini OCR request failed (%s) after %d attempt(s).' % (
                    _failure_reason(exc, api_key), attempt
                )
        if failure_message is not None:
            raise RuntimeError(failure_message)

        text = _response_text(response)
        usage = getattr(response, 'usage_metadata', None)
        candidates = getattr(response, 'candidates', None) or []
        candidate_count = len(candidates)
        deadline_exhausted = time.monotonic() > deadline
        resolved_model = getattr(response, 'model_version', None)
        _emit_gemini_attempt({
            'event': 'gemini_ocr_attempt',
            'capture_id': str(capture_id) if capture_id is not None else None,
            'model': configured_model,
            'resolved_model': (
                _sanitize_error(str(resolved_model), api_key)
                if resolved_model is not None else None
            ),
            'attempt': attempt,
            'max_attempts': GEMINI_MAX_ATTEMPTS,
            'outcome': (
                'deadline_exceeded' if deadline_exhausted
                else 'success' if text else 'empty_response'
            ),
            'duration_ms': int((time.monotonic() - attempt_start) * 1000),
            'timeout_ms': request_timeout_ms,
            'http_status': None,
            'response_id': getattr(response, 'response_id', None),
            'candidate_count': candidate_count,
            'finish_reason': _finish_reason(response),
            'prompt_token_count': _metadata_value(usage, 'prompt_token_count'),
            'candidates_token_count': _metadata_value(usage, 'candidates_token_count'),
            'thoughts_token_count': _metadata_value(usage, 'thoughts_token_count'),
            'cached_content_token_count': _metadata_value(
                usage, 'cached_content_token_count'
            ),
            'total_token_count': _metadata_value(usage, 'total_token_count'),
        }, level=logging.INFO if text else logging.WARNING)
        if deadline_exhausted:
            raise RuntimeError(
                'Gemini OCR could not complete within the %d-second overall deadline.'
                % GEMINI_OVERALL_DEADLINE_SECONDS
            )
        if not text:
            raise RuntimeError('Gemini returned an empty response.')
        return {'text': text, 'engine': 'gemini', 'model': configured_model}

    raise RuntimeError('Gemini OCR did not complete within the retry limit.')
