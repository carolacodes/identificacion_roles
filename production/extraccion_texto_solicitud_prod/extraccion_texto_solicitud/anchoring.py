from __future__ import annotations

import re
from typing import Optional, Tuple

from rapidfuzz import fuzz

from .models import AnchorConfig, AnchorResult


def _find_whitespace_insensitive(
    clean_pred: str,
    ocr_text: str,
) -> Optional[Tuple[int, int]]:
    """Finds an exact match in ocr_text ignoring differences in whitespace/newlines."""
    tokens = clean_pred.split()
    if not tokens:
        return None
    pattern = r"\s+".join(re.escape(tok) for tok in tokens)
    match = re.search(pattern, ocr_text)
    if match:
        return match.start(), match.end()
    return None


def _refine_span_boundaries(
    clean_pred: str,
    ocr_text: str,
    start: int,
    end: int,
    anchor_len: int,
) -> Tuple[int, int]:
    """Refines fuzzy span boundaries to avoid trailing bleed or mid-word truncation."""
    pred_tokens = clean_pred.split()
    if not pred_tokens:
        return start, end

    # Pin the exact end using the last few tokens of the prediction
    for n_tokens in (5, 4, 3, 2, 1):
        if len(pred_tokens) >= n_tokens:
            tail_pattern = r"\s+".join(re.escape(t) for t in pred_tokens[-n_tokens:])
            window_start = max(start, end - anchor_len * 2)
            window_end = min(len(ocr_text), end + anchor_len)
            matches = list(re.finditer(tail_pattern, ocr_text[window_start:window_end]))
            if matches:
                best = min(matches, key=lambda m: abs((window_start + m.end()) - end))
                end = window_start + best.end()
                break

    # Pin the exact start using the first few tokens of the prediction
    for n_tokens in (5, 4, 3, 2, 1):
        if len(pred_tokens) >= n_tokens:
            head_pattern = r"\s+".join(re.escape(t) for t in pred_tokens[:n_tokens])
            window_start = max(0, start - anchor_len)
            window_end = min(end, start + anchor_len * 2)
            matches = list(re.finditer(head_pattern, ocr_text[window_start:window_end]))
            if matches:
                best = min(matches, key=lambda m: abs((window_start + m.start()) - start))
                start = window_start + best.start()
                break

    # Safety guard: never cut in the middle of an alphanumeric word
    if 0 < start < len(ocr_text) and ocr_text[start - 1].isalnum() and ocr_text[start].isalnum():
        while start > 0 and ocr_text[start - 1].isalnum():
            start -= 1

    if 0 < end < len(ocr_text) and ocr_text[end - 1].isalnum() and ocr_text[end].isalnum():
        while end < len(ocr_text) and ocr_text[end].isalnum():
            end += 1

    return start, end


def _anchor_head_tail(
    clean_pred: str,
    ocr_text: str,
    config: AnchorConfig,
) -> Optional[AnchorResult]:
    """Anchors start and end independently so skipped page footers/headers do not truncate the tail."""
    head = clean_pred[: config.anchor_len]
    tail = clean_pred[-config.anchor_len :]

    head_al = fuzz.partial_ratio_alignment(head, ocr_text)
    if not head_al or head_al.score < config.min_score:
        return None

    start = head_al.dest_start
    search_end = min(len(ocr_text), start + len(clean_pred) + config.max_internal_gap)
    tail_al = fuzz.partial_ratio_alignment(tail, ocr_text[start:search_end])
    if not tail_al or tail_al.score < config.min_score:
        return None

    end = start + tail_al.dest_end
    if end <= start:
        return None

    start, end = _refine_span_boundaries(
        clean_pred, ocr_text, start, end, anchor_len=config.anchor_len
    )
    if end <= start:
        return None

    avg_score = round((float(head_al.score) + float(tail_al.score)) / 2.0, 2)
    return AnchorResult(
        aligned_text=ocr_text[start:end],
        span_inicio=start,
        span_fin=end,
        score_similitud=avg_score,
        es_exacto=False,
    )


def anchor_to_ocr(
    predicted_text: str,
    ocr_text: str,
    config: Optional[AnchorConfig] = None,
) -> AnchorResult:
    """Aligns predicted text back to the source OCR text to guarantee exact substring spans."""
    cfg = config or AnchorConfig()

    if not predicted_text or not ocr_text:
        return AnchorResult(aligned_text=predicted_text or "")

    clean_pred = predicted_text.strip()
    if not clean_pred:
        return AnchorResult(aligned_text="")

    # 1. Exact substring match
    pos = ocr_text.find(clean_pred)
    if pos != -1:
        return AnchorResult(
            aligned_text=clean_pred,
            span_inicio=pos,
            span_fin=pos + len(clean_pred),
            score_similitud=100.0,
            es_exacto=True,
        )

    # 2. Exact match modulo whitespace/newline normalization
    ws_match = _find_whitespace_insensitive(clean_pred, ocr_text)
    if ws_match is not None:
        start, end = ws_match
        return AnchorResult(
            aligned_text=ocr_text[start:end],
            span_inicio=start,
            span_fin=end,
            score_similitud=100.0,
            es_exacto=True,
        )

    # 3. Head/tail independent anchoring for long texts to survive internal page breaks
    if len(clean_pred) > cfg.min_long_text_len:
        head_tail_match = _anchor_head_tail(clean_pred, ocr_text, cfg)
        if head_tail_match is not None:
            return head_tail_match

    # 4. Fuzzy alignment fallback
    alignment = fuzz.partial_ratio_alignment(clean_pred, ocr_text)
    if alignment and alignment.score >= cfg.min_score:
        start, end = _refine_span_boundaries(
            clean_pred,
            ocr_text,
            alignment.dest_start,
            alignment.dest_end,
            anchor_len=cfg.anchor_len,
        )
        return AnchorResult(
            aligned_text=ocr_text[start:end],
            span_inicio=start,
            span_fin=end,
            score_similitud=round(float(alignment.score), 2),
            es_exacto=False,
        )

    return AnchorResult(aligned_text=clean_pred)
