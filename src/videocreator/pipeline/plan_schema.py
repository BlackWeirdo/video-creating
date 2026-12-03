"""Schemas the writer and checker AI roles must answer with, and per-platform caption limits."""
from __future__ import annotations

from pydantic import BaseModel, Field

DEFAULT_FORMULAS: tuple[str, ...] = (
    "hook-first",
    "problem-solution",
    "demo-result",
    "story-emotion",
    "collection",
)

WORDS_PER_SECOND: dict[str, float] = {
    "vi": 3.5,
    "en": 2.6,
    "none": 1.8,
}


PLATFORM_CHAR_LIMITS: dict[str, int] = {
    "facebook": 2200,
    "instagram": 2200,
    "threads": 500,
    "tiktok": 2200,
}


PLATFORM_HASHTAG_LIMITS: dict[str, int] = {
    "facebook": 5,
    "instagram": 8,
    "threads": 1,
    "tiktok": 6,
}


class PlatformCaption(BaseModel):
    text: str = Field(description="Nội dung caption cho nền tảng này")
    hashtags: list[str] = Field(description="Danh sách hashtag (không vượt giới hạn nền tảng)")


class PlatformCaptions(BaseModel):
    facebook: PlatformCaption
    instagram: PlatformCaption
    threads: PlatformCaption
    tiktok: PlatformCaption


class PlannedShot(BaseModel):
    shot_id: int = Field(description="ID của shot có thật trong danh sách được cung cấp")
    start_s: float = Field(description="Mốc bắt đầu trong footage gốc (giây)")
    duration_s: float = Field(description="Thời lượng lấy của shot (giây, >= 0.7)")
    text: str = Field(description="Dòng phụ đề/lời thoại ngắn cho shot này")


class VideoPlanItem(BaseModel):
    formula: str = Field(
        description="Tên công thức dựng (VD: hook-first, problem-solution, demo-result, story-emotion, collection)"
    )
    title: str = Field(description="Tiêu đề ngắn gọn của kịch bản")
    shots: list[PlannedShot] = Field(description="Danh sách các shot theo thứ tự xuất hiện")
    captions: PlatformCaptions = Field(description="4 bộ caption riêng cho Facebook, Instagram, Threads, TikTok")


class ScriptDraft(BaseModel):
    formula: str = Field(
        description="Tên công thức dựng (VD: hook-first, problem-solution, demo-result, story-emotion, collection)"
    )
    title: str = Field(description="Tiêu đề ngắn gọn của kịch bản")
    hook_options: list[str] = Field(
        min_length=3,
        max_length=3,
        description="Đúng 3 phương án câu mở đầu (0–3s) theo 3 kiểu khác nhau (câu hỏi / khẳng định gây tò mò / nêu vấn đề hoặc kết quả trước), mỗi câu tối đa 14 từ",
    )
    chosen_hook: int = Field(
        ge=0,
        le=2,
        description="Chỉ số phương án mở đầu được chọn (0, 1 hoặc 2) trong `hook_options`",
    )
    lines: list[str] = Field(
        min_length=2,
        description="Danh sách các dòng lời thoại/phụ đề theo nhịp; `lines[0]` là câu mở đầu (không được rỗng), các dòng sau có thể để rỗng (`\"\"`) cho nhịp chỉ có hình. Tổng số từ (tách bằng dấu cách) của tất cả các dòng phải nằm gọn trong ngân sách từ được giao.",
    )


class ScriptBatch(BaseModel):
    scripts: list[ScriptDraft] = Field(
        description="Danh sách các bản nháp kịch bản lời thoại trước khi chọn shot"
    )


class ShotForLine(BaseModel):
    shot_id: int = Field(description="ID của shot có thật trong danh sách được cung cấp")
    start_s: float = Field(description="Mốc bắt đầu trong footage gốc (giây)")
    duration_s: float = Field(description="Thời lượng lấy của shot (giây, >= 0.7)")


class ShotMapping(BaseModel):
    shots: list[ShotForLine] = Field(
        description="Đúng một shot cho mỗi dòng lời trong kịch bản, xếp đúng thứ tự"
    )
    captions: PlatformCaptions = Field(
        description="4 bộ caption riêng cho Facebook, Instagram, Threads, TikTok"
    )


class FactCheckResult(BaseModel):
    unverified_claims: list[str] = Field(
        description="Danh sách nguyên văn các câu/cụm từ trong lời thoại hoặc caption tự bịa thông số không có trong facts_json; rỗng nếu hoàn toàn hợp lệ"
    )
