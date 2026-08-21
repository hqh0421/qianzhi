"""DOCX 样式分析与应用工具函数。

为 file_analyze_docx_template 和 file_generate_docx 提供共享能力：
- 从模板 DOCX 中提取有效样式（含中西文字体、字号、加粗、行距、页边距）
- 无模板时构建中文友好的默认样式
- 按行拆分内容并自动识别标题/正文角色
- 将解析后的样式应用到新文档
"""

from __future__ import annotations

import enum
import io
import re
from dataclasses import asdict, dataclass, field
from typing import Any

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Length, Pt


class ParagraphRole(enum.Enum):
    """段落角色。"""

    TITLE = "title"
    HEADING1 = "heading1"
    HEADING2 = "heading2"
    HEADING3 = "heading3"
    BODY = "body"


@dataclass
class ResolvedStyle:
    """解析后的角色样式。"""

    style_name: str | None = None
    font_name: str | None = None
    east_asia_font: str | None = None
    font_size_pt: float | None = None
    bold: bool | None = None
    italic: bool | None = None
    line_spacing: float | None = None
    space_before_pt: float | None = None
    space_after_pt: float | None = None
    alignment: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PageProfile:
    """页面设置。"""

    width_mm: float | None = None
    height_mm: float | None = None
    left_margin_mm: float | None = None
    right_margin_mm: float | None = None
    top_margin_mm: float | None = None
    bottom_margin_mm: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class StyleProfile:
    """模板样式配置。"""

    page: PageProfile = field(default_factory=PageProfile)
    roles: dict[str, ResolvedStyle] = field(default_factory=dict)
    available_styles: list[str] = field(default_factory=list)
    samples: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "page": self.page.to_dict(),
            "roles": {k: v.to_dict() for k, v in self.roles.items()},
            "available_styles": self.available_styles,
            "samples": self.samples,
        }


# 常用中文字体回退
_FALLBACK_BODY_FONT = "SimSun"
_FALLBACK_BODY_EA_FONT = "宋体"
_FALLBACK_TITLE_FONT = "SimHei"
_FALLBACK_TITLE_EA_FONT = "黑体"

# EMU -> mm 的系数（1 mm = 36000 EMU）
_EMU_PER_MM = 36000


# ---------------------------------------------------------------------------
# East Asia 字体读写
# ---------------------------------------------------------------------------
def _rfonts_from_font(font) -> Any | None:
    """从 python-docx 的 Font 对象中获取 rFonts 元素。"""
    element = getattr(font, "_element", None)
    if element is None:
        return None
    run_props = element
    return getattr(run_props, "rFonts", None)


def get_east_asia_font(font) -> str | None:
    """读取 Font 对象的 East Asia 字体（w:eastAsia）。"""
    rfonts = _rfonts_from_font(font)
    if rfonts is None:
        return None
    return rfonts.get(qn("w:eastAsia"))


def set_east_asia_font(font, font_name: str) -> None:
    """设置 Font 对象的 East Asia 字体（w:eastAsia）。"""
    rfonts = _rfonts_from_font(font)
    if rfonts is None:
        return
    rfonts.set(qn("w:eastAsia"), font_name)


# ---------------------------------------------------------------------------
# 数值转换辅助
# ---------------------------------------------------------------------------
def _to_mm(value: Length | int | None) -> float | None:
    if value is None:
        return None
    if isinstance(value, Length):
        return value / _EMU_PER_MM
    # 已经是 EMU 整数
    return value / _EMU_PER_MM


def _to_pt(value: Length | int | float | None) -> float | None:
    if value is None:
        return None
    if isinstance(value, Length):
        return value.pt
    if isinstance(value, (int, float)):
        # 如果传入的是 Pt 值（浮点），直接返回
        return float(value)
    return None


def _to_line_spacing(value: Any) -> float | None:
    """把 line_spacing 转成倍数；如果是 Length 则忽略（暂不处理固定值行距）。"""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def _alignment_name(value: Any) -> str | None:
    if value is None:
        return None
    mapping = {
        WD_ALIGN_PARAGRAPH.LEFT: "LEFT",
        WD_ALIGN_PARAGRAPH.CENTER: "CENTER",
        WD_ALIGN_PARAGRAPH.RIGHT: "RIGHT",
        WD_ALIGN_PARAGRAPH.JUSTIFY: "JUSTIFY",
    }
    return mapping.get(value)


# ---------------------------------------------------------------------------
# 样式继承解析
# ---------------------------------------------------------------------------
def _resolve_font_attr(style, attr_name: str) -> Any:
    """沿 style.base_style 链解析字体属性。"""
    current = style
    while current is not None:
        font = current.font
        value = getattr(font, attr_name, None)
        if value is not None:
            return value
        current = getattr(current, "base_style", None)
    return None


def _resolve_paragraph_attr(style, attr_name: str) -> Any:
    """沿 style.base_style 链解析段落格式属性。"""
    current = style
    while current is not None:
        pf = current.paragraph_format
        value = getattr(pf, attr_name, None)
        if value is not None:
            return value
        current = getattr(current, "base_style", None)
    return None


def _extract_style(style) -> ResolvedStyle:
    """从单个 style 对象提取有效样式（含继承）。"""
    font_name = _resolve_font_attr(style, "name")
    font_size = _resolve_font_attr(style, "size")
    bold = _resolve_font_attr(style, "bold")
    italic = _resolve_font_attr(style, "italic")
    east_asia = None
    # 先尝试从 style 本身的 font 元素读取 eastAsia
    current = style
    while current is not None and east_asia is None:
        east_asia = get_east_asia_font(current.font)
        current = getattr(current, "base_style", None)

    line_spacing = _to_line_spacing(_resolve_paragraph_attr(style, "line_spacing"))
    space_before = _resolve_paragraph_attr(style, "space_before")
    space_after = _resolve_paragraph_attr(style, "space_after")
    alignment = _alignment_name(_resolve_paragraph_attr(style, "alignment"))

    return ResolvedStyle(
        style_name=style.name if style else None,
        font_name=font_name,
        east_asia_font=east_asia,
        font_size_pt=_to_pt(font_size),
        bold=bold,
        italic=italic,
        line_spacing=line_spacing,
        space_before_pt=_to_pt(space_before),
        space_after_pt=_to_pt(space_after),
        alignment=alignment,
    )


def _synthesize_style(
    base: ResolvedStyle,
    style_name: str | None = None,
    bold: bool = True,
    size_delta: float = 0.0,
) -> ResolvedStyle:
    """基于基础样式合成新角色样式。"""
    size = base.font_size_pt
    if size is not None and size_delta:
        size = max(8.0, size + size_delta)
    return ResolvedStyle(
        style_name=style_name or base.style_name,
        font_name=base.font_name,
        east_asia_font=base.east_asia_font,
        font_size_pt=size,
        bold=bold if base.bold is None else (base.bold or bold),
        italic=base.italic,
        line_spacing=base.line_spacing,
        space_before_pt=base.space_before_pt,
        space_after_pt=base.space_after_pt,
        alignment=base.alignment,
    )


# ---------------------------------------------------------------------------
# 段落角色分类
# ---------------------------------------------------------------------------
_HEADING1_RE = re.compile(r"^[一二三四五六七八九十百千万]+、")
_HEADING2_RE = re.compile(r"^（[一二三四五六七八九十百千万]+）")
_HEADING3_RE = re.compile(r"^\d+[\.、]")
_LABEL_RE = re.compile(
    r"^(教师活动|学生活动|目的|方法|环节|基础层|提升层|拓展层|"
    r"教学重点|教学难点|教学目标|知识与技能|过程与方法|情感态度与价值观|"
    r"目标达成情况|教学亮点与不足|改进措施|基础巩固|实践拓展)[：:\s]"
)


def classify_paragraph(text: str) -> ParagraphRole:
    """根据行首特征判断段落角色。"""
    stripped = text.strip()
    if not stripped:
        return ParagraphRole.BODY
    if _HEADING1_RE.match(stripped):
        return ParagraphRole.HEADING1
    if _HEADING2_RE.match(stripped):
        return ParagraphRole.HEADING2
    if _HEADING3_RE.match(stripped):
        return ParagraphRole.HEADING3
    if _LABEL_RE.match(stripped):
        return ParagraphRole.HEADING3
    return ParagraphRole.BODY


# ---------------------------------------------------------------------------
# 模板样式提取
# ---------------------------------------------------------------------------
def _sample_paragraphs(document: Document, limit: int = 20) -> list[dict[str, Any]]:
    samples = []
    for i, para in enumerate(document.paragraphs[:limit]):
        text = para.text.strip()
        if not text:
            continue
        style_name = para.style.name if para.style else None
        first_run = para.runs[0] if para.runs else None
        font_name = None
        east_asia = None
        font_size = None
        bold = None
        if first_run:
            font_name = first_run.font.name
            east_asia = get_east_asia_font(first_run.font)
            font_size = _to_pt(first_run.font.size)
            bold = first_run.font.bold
        samples.append({
            "index": i,
            "text": text[:200],
            "style": style_name,
            "font": font_name,
            "east_asia_font": east_asia,
            "size_pt": font_size,
            "bold": bold,
        })
    return samples


def extract_profile(document: Document) -> StyleProfile:
    """从 Document 中提取结构化样式配置。"""
    section = document.sections[0] if document.sections else None
    page = PageProfile(
        width_mm=_to_mm(section.page_width) if section else None,
        height_mm=_to_mm(section.page_height) if section else None,
        left_margin_mm=_to_mm(section.left_margin) if section else None,
        right_margin_mm=_to_mm(section.right_margin) if section else None,
        top_margin_mm=_to_mm(section.top_margin) if section else None,
        bottom_margin_mm=_to_mm(section.bottom_margin) if section else None,
    )

    available_styles = [s.name for s in document.styles]

    # 解析基础 Normal 样式
    normal_style = document.styles["Normal"] if "Normal" in available_styles else None
    normal = _extract_style(normal_style) if normal_style else ResolvedStyle()

    # 解析各角色样式；不存在时从 Normal 合成
    def _role_style(name_candidates: list[str], bold: bool = True, size_delta: float = 0.0) -> ResolvedStyle:
        for name in name_candidates:
            if name in available_styles:
                resolved = _extract_style(document.styles[name])
                # 如果模板没明确指定加粗，角色默认仍需加粗
                if resolved.bold is None:
                    resolved.bold = bold
                return resolved
        return _synthesize_style(normal, style_name=normal.style_name, bold=bold, size_delta=size_delta)

    roles = {
        "title": _role_style(["Title", "Heading 1", "标题"], bold=True, size_delta=4.0),
        "heading1": _role_style(["Heading 1", "标题 1", "Heading1"], bold=True, size_delta=2.0),
        "heading2": _role_style(["Heading 2", "标题 2", "Heading2"], bold=True, size_delta=1.0),
        "heading3": _role_style(["Heading 3", "标题 3", "Heading3"], bold=True, size_delta=0.0),
        "body": normal,
    }

    # 如果整体没有中文字体，给各角色补默认中文字体
    title_roles = {"title", "heading1", "heading2", "heading3"}
    for role_name, style in roles.items():
        if style.font_name is None:
            style.font_name = _FALLBACK_TITLE_FONT if role_name in title_roles else _FALLBACK_BODY_FONT
        if style.east_asia_font is None:
            style.east_asia_font = _FALLBACK_TITLE_EA_FONT if role_name in title_roles else _FALLBACK_BODY_EA_FONT
        if style.line_spacing is None:
            style.line_spacing = 1.5

    samples = _sample_paragraphs(document)
    return StyleProfile(page=page, roles=roles, available_styles=available_styles, samples=samples)


# ---------------------------------------------------------------------------
# 无模板时的中文默认样式
# ---------------------------------------------------------------------------
def _ensure_style_exists(document: Document, name: str) -> Any:
    try:
        return document.styles[name]
    except KeyError:
        return None


def _configure_fallback_style(document: Document) -> None:
    """为空白文档配置中文友好的默认样式。"""
    normal = document.styles["Normal"]
    normal.font.name = _FALLBACK_BODY_FONT
    normal.font.size = Pt(12)
    set_east_asia_font(normal.font, _FALLBACK_BODY_EA_FONT)
    normal.paragraph_format.line_spacing = 1.5

    heading_configs = [
        ("Heading 1", _FALLBACK_TITLE_FONT, Pt(16), True),
        ("Heading 2", _FALLBACK_TITLE_FONT, Pt(14), True),
        ("Heading 3", _FALLBACK_TITLE_FONT, Pt(12), True),
        ("Title", _FALLBACK_TITLE_FONT, Pt(18), True),
    ]
    for name, font, size, bold in heading_configs:
        style = _ensure_style_exists(document, name)
        if style is None:
            continue
        style.font.name = font
        style.font.size = size
        style.font.bold = bold
        set_east_asia_font(style.font, _FALLBACK_TITLE_EA_FONT)

    # 页边距设为常见中文文档默认值
    section = document.sections[0]
    section.left_margin = section.right_margin = Pt(3.17 * 28.35)
    section.top_margin = section.bottom_margin = Pt(2.54 * 28.35)


def build_fallback_profile(document: Document) -> StyleProfile:
    """构建无模板时的中文默认样式配置。"""
    _configure_fallback_style(document)
    return extract_profile(document)


# ---------------------------------------------------------------------------
# 清空文档 body（保留页面设置）
# ---------------------------------------------------------------------------
def clear_document_body(document: Document) -> None:
    """清空文档 body 中的段落和表格，但保留 sectPr 页面设置。"""
    body = document.element.body
    for child in list(body):
        tag = getattr(child, "tag", None)
        if tag is not None:
            # 只删除段落和表格，保留 sectPr 和其他设置
            if tag.endswith("}p") or tag.endswith("}tbl"):
                body.remove(child)


# ---------------------------------------------------------------------------
# 应用样式到文档
# ---------------------------------------------------------------------------
def _apply_run_formatting(run, style: ResolvedStyle) -> None:
    """将 ResolvedStyle 中的字体属性应用到 run。"""
    if style.font_name:
        run.font.name = style.font_name
    if style.east_asia_font:
        set_east_asia_font(run.font, style.east_asia_font)
    if style.font_size_pt:
        run.font.size = Pt(style.font_size_pt)
    if style.bold is not None:
        run.font.bold = style.bold
    if style.italic is not None:
        run.font.italic = style.italic


def _apply_paragraph_formatting(para, style: ResolvedStyle) -> None:
    """将 ResolvedStyle 中的段落格式应用到 para。"""
    pf = para.paragraph_format
    if style.line_spacing is not None:
        pf.line_spacing = style.line_spacing
    if style.space_before_pt is not None:
        pf.space_before = Pt(style.space_before_pt)
    if style.space_after_pt is not None:
        pf.space_after = Pt(style.space_after_pt)
    if style.alignment:
        mapping = {
            "LEFT": WD_ALIGN_PARAGRAPH.LEFT,
            "CENTER": WD_ALIGN_PARAGRAPH.CENTER,
            "RIGHT": WD_ALIGN_PARAGRAPH.RIGHT,
            "JUSTIFY": WD_ALIGN_PARAGRAPH.JUSTIFY,
        }
        if style.alignment in mapping:
            pf.alignment = mapping[style.alignment]


def apply_profile_to_document(
    document: Document,
    content: str,
    title: str | None,
    profile: StyleProfile,
) -> None:
    """根据 StyleProfile 将内容写入文档。"""
    clear_document_body(document)

    # 准备所有文本行
    lines: list[tuple[str, ParagraphRole]] = []
    if title:
        lines.append((title.strip(), ParagraphRole.TITLE))

    for raw_line in content.split("\n"):
        line = raw_line.strip()
        if not line:
            continue
        role = classify_paragraph(line)
        lines.append((line, role))

    # 写入
    for text, role in lines:
        style = profile.roles.get(role.value, profile.roles.get("body", ResolvedStyle()))
        # 优先使用模板里存在的 style_name，否则回退 Normal
        style_name = style.style_name if style.style_name and style.style_name in profile.available_styles else "Normal"
        para = document.add_paragraph(text, style=style_name)
        # 对 run 应用直接格式化（确保中文字体、加粗等生效）
        for run in para.runs:
            _apply_run_formatting(run, style)
        _apply_paragraph_formatting(para, style)


def document_to_bytes(document: Document) -> bytes:
    """将 Document 保存为 bytes。"""
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()
