"""Product visual fidelity verification for AI-generated shots (WP-0.5)."""
from __future__ import annotations

import contextlib
import contextvars
import logging
import shutil
from collections.abc import Iterator

from pydantic import BaseModel, Field

from videocreator.ai import AIError, AIProvider, BudgetExceeded, ProviderAuthError, get_provider
from videocreator.jobs import QuotaWaitRequested
from videocreator.paths import AppPaths
from videocreator.pipeline.assembly import load_shot_source
from videocreator.pipeline.ffmpeg import run_ffmpeg
from videocreator.pipeline.probe import probe_video
from videocreator.pipeline.quality_frames import extract_score_frames
from videocreator.catalog.products import get_product
from videocreator.safe_paths import resolve_within

logger = logging.getLogger("videocreator.pipeline.fidelity")

FIDELITY_CONFIDENCE_THRESHOLD = 0.7

_VISION_OVERRIDE_CTX: contextvars.ContextVar[AIProvider | None] = contextvars.ContextVar(
    "videocreator_fidelity_vision_override", default=None
)


@contextlib.contextmanager
def bind_fidelity_vision_provider(provider: AIProvider | None) -> Iterator[None]:
    """Binds an in-process `AIProvider` for `check_product_fidelity` within the current context."""
    token = _VISION_OVERRIDE_CTX.set(provider)
    try:
        yield
    finally:
        _VISION_OVERRIDE_CTX.reset(token)


class FidelityVerdict(BaseModel):
    same_product: bool = Field(
        description="True nếu sản phẩm trong cảnh video khớp đúng sản phẩm trong ảnh gốc tham chiếu"
    )
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Độ tự tin từ 0.0 đến 1.0",
    )
    reason: str = Field(
        default="",
        description="Mô tả ngắn gọn điểm giống hoặc sai khác về kiểu dáng, màu sắc, chất liệu, chi tiết",
    )


def _sample_two_shot_times(start_s: float, end_s: float, total_duration_s: float) -> list[float]:
    eff_end = end_s if end_s > start_s else total_duration_s
    span = max(0.2, eff_end - start_s)
    last_safe = max(0.0, total_duration_s - 0.05)
    t1 = min(last_safe, round(start_s + span * 0.28, 2))
    t2 = min(last_safe, round(start_s + span * 0.72, 2))
    if abs(t2 - t1) < 0.15 and total_duration_s >= 0.4:
        t1 = min(last_safe, round(start_s + 0.1, 2))
        t2 = min(last_safe, round(max(t1 + 0.2, eff_end - 0.1), 2))
    return [t1, t2] if t2 > t1 else [t1]


def check_product_fidelity(
    paths: AppPaths,
    shot_id: int,
    product_id: int,
    *,
    vision_provider: AIProvider | None = None,
) -> tuple[bool, str]:
    """Compares 2 frames extracted from `shot_id` against `product_id`'s reference photo via `vision`.

    Returns `(passed, reason)` where `passed` requires `same_product and confidence >= 0.7`.
    """
    product = get_product(paths.db_file, int(product_id))
    if product is None:
        raise LookupError(f"Product #{product_id} not found")

    images = product.get("images") or []
    if not images:
        return True, "Sản phẩm chưa có ảnh tham chiếu gốc để đối chiếu"

    prod_img = resolve_within(paths.media_dir, str(images[0]))
    if not prod_img.is_file():
        return True, "Không tìm thấy tệp ảnh sản phẩm gốc trên ổ đĩa"

    shot_row, video_file = load_shot_source(paths, int(shot_id))
    info = probe_video(video_file)
    start_s = float(shot_row.get("start_s") or 0.0)
    end_s = float(shot_row.get("end_s") or 0.0)
    times = _sample_two_shot_times(start_s, end_s, float(info.duration_s))

    work_dir = paths.work_dir / f"fidelity_s{int(shot_id)}_p{int(product_id)}"
    try:
        work_dir.mkdir(parents=True, exist_ok=True)
        frames = extract_score_frames(video_file, times, work_dir)
        if not frames:
            return False, "Không trích xuất được khung hình từ cảnh sinh AI để kiểm định sản phẩm"

        ref_jpg = work_dir / "ref_product_01.jpg"
        run_ffmpeg(
            [
                "-i",
                str(prod_img.resolve()),
                "-frames:v",
                "1",
                "-q:v",
                "2",
                str(ref_jpg.resolve()),
            ]
        )

        thumbs = [ref_jpg, *[frame_path for _, frame_path in frames]]
        prod_name = str(product.get("name") or f"Sản phẩm #{product_id}")
        material = str(product.get("material") or "").strip()
        mat_note = f" (chất liệu/đặc điểm: {material})" if material else ""
        prompt = (
            f"Bạn là chuyên gia kiểm định hình ảnh sản phẩm thương mại.\n"
            f"Sản phẩm gốc cần kiểm tra: {prod_name}{mat_note}.\n"
            f"- Ảnh đầu tiên (`ref_product_01.jpg`) là ẢNH CHỤP THẬT chuẩn gốc của sản phẩm.\n"
            f"- Các ảnh tiếp theo (`frame_01.jpg`, `frame_02.jpg`) / video đính kèm là cảnh vừa sinh bằng AI.\n\n"
            f"Hãy đối chiếu nghiêm ngặt kiểu dáng, cấu trúc, màu sắc chủ đạo và chi tiết nhận diện của sản phẩm:\n"
            f"1. Đặt `same_product = true` chỉ khi sản phẩm xuất hiện rõ trong cảnh sinh AI và khớp đúng sản phẩm gốc "
            f"(không bị biến dạng sang mẫu khác, không đổi màu sắc/hình khối cơ bản).\n"
            f"2. Chấm `confidence` trong đoạn [0.0, 1.0].\n"
            f"3. Ghi `reason` ngắn gọn nêu rõ điểm khớp hoặc điểm sai lệch cụ thể."
        )

        eff_provider = vision_provider or _VISION_OVERRIDE_CTX.get()
        vis = eff_provider if eff_provider is not None else get_provider(paths, "vision")
        try:
            verdict = vis.describe_video(
                video_file,
                prompt,
                FidelityVerdict,
                thumbnails=thumbs,
            )
        except (QuotaWaitRequested, BudgetExceeded):
            raise
        except (ProviderAuthError, AIError) as exc:
            logger.warning(
                "Skipping product fidelity check on shot #%d (vision provider unavailable: %s)",
                shot_id,
                exc,
            )
            return True, f"Bỏ qua kiểm tra độ giống do Vision AI chưa cấu hình ({str(exc)[:140]})"

        reason = verdict.reason.strip() or (
            "Khớp sản phẩm gốc" if verdict.same_product else "Hình dáng sản phẩm sai lệch so với ảnh gốc"
        )
        passed = bool(
            verdict.same_product and float(verdict.confidence) >= FIDELITY_CONFIDENCE_THRESHOLD
        )
        if not passed and verdict.same_product:
            reason = (
                f"Độ tự tin thấp ({verdict.confidence:.2f} < {FIDELITY_CONFIDENCE_THRESHOLD}): {reason}"
            )
        return passed, reason[:400]
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


__all__ = [
    "FIDELITY_CONFIDENCE_THRESHOLD",
    "FidelityVerdict",
    "bind_fidelity_vision_provider",
    "check_product_fidelity",
]
