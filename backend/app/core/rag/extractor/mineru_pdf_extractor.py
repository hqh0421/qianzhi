"""MinerU PDF 解析器 - 在线 API 调用版。

调用 MinerU 在线 API（https://mineru.net/）解析 PDF 文档。

API 流程：
1. POST /api/v4/file-urls/batch - 获取上传 URL
2. PUT file -> 上传 URL
3. GET /api/v4/extract-results/batch/{batch_id} - 轮询解析结果
"""

from __future__ import annotations

import io
import json
import os
import re
import time
from pathlib import Path
from typing import Any

import requests

from app.config import settings
from app.core.rag.entities.document import Document
from app.core.rag.extractor.base import BaseExtractor
from app.libs.logging import get_logger

logger = get_logger("rag.extractor.mineru")

# MinerU API 配置
MINERU_API_BASE = "https://mineru.net"
MINERU_API_V4 = f"{MINERU_API_BASE}/api/v4"
MINERU_TIMEOUT = 1800  # 30 分钟
MINERU_POLL_INTERVAL = 5  # 轮询间隔（秒）
MINERU_MAX_POLL = 360  # 最大轮询次数（30 分钟）


class MinerUPdfExtractor(BaseExtractor):
    """MinerU 在线 PDF 解析器。

    通过 MinerU 在线 API 将 PDF 解析为结构化 Markdown 内容，
    支持文本、表格、图片、公式等元素的提取。
    """

    def __init__(
        self,
        file_path: str | Path,
        source_name: str | None = None,
        api_key: str | None = None,
    ):
        super().__init__(file_path, source_name)
        self.api_key = api_key or settings.mineru_api_key or os.environ.get("MINERU_API_KEY", "")
        if self.api_key.startswith("Bearer "):
            self.api_key = self.api_key[7:]

        self._headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        # 创建独立的 session，不继承系统代理（避免代理拦截 MinerU API）
        self._session = requests.Session()
        self._session.trust_env = False
        self._session.proxies = {"http": "", "https": ""}
        self._session.headers.update(self._headers)

    @property
    def is_available(self) -> bool:
        if not self.api_key:
            return False
        try:
            resp = self._session.get(
                f"{MINERU_API_BASE}/apiManage/docs",
                timeout=5,
            )
            return resp.status_code == 200
        except Exception:
            return False

    def extract(self) -> list[Document]:
        """提取 PDF 文档内容。"""
        if not self.api_key:
            logger.error("MinerU API key not configured")
            return [self._empty_doc("MinerU API key not configured")]

        logger.info("Extracting PDF via MinerU API: %s", self.source_name)

        try:
            # 1. 获取上传 URL
            batch_id, upload_url = self._get_upload_url()
            logger.info("Got upload URL for batch_id=%s", batch_id)

            # 2. 上传文件
            self._upload_file(upload_url)
            logger.info("File uploaded, batch_id=%s", batch_id)

            # 3. 轮询结果
            result = self._poll_result(batch_id)
            logger.info("Got result for batch_id=%s", batch_id)

            # 4. 解析结果
            documents = self._parse_result(result)
            logger.info(
                "MinerU parse completed: %d documents from %s",
                len(documents),
                self.source_name,
            )
            return documents

        except Exception as e:
            logger.error("MinerU parse failed for %s: %s", self.source_name, e)
            return [self._empty_doc(str(e))]

    def _get_upload_url(self) -> tuple[str, str]:
        """获取文件上传 URL。

        Returns:
            (batch_id, upload_url)
        """
        file_name = Path(self.file_path).name
        payload = {
            "files": [{"name": file_name, "data_id": file_name}],
            "model_version": "vlm",
        }
        resp = self._session.post(
            f"{MINERU_API_V4}/file-urls/batch",
            json=payload,
            timeout=30,
        )
        self._check_response(resp)
        data = resp.json()["data"]
        return data["batch_id"], data["file_urls"][0]

    def _upload_file(self, upload_url: str):
        """上传文件到 MinerU 的临时存储。

        MinerU 要求直接 PUT 文件内容，不需要 Content-Type 头。
        """
        file_path = Path(self.file_path)
        with open(file_path, "rb") as f:
            file_data = f.read()

        # 文件上传也用独立 session（不继承系统代理）
        upload_session = requests.Session()
        upload_session.trust_env = False
        upload_session.proxies = {"http": "", "https": ""}
        resp = upload_session.put(
            upload_url,
            data=file_data,
            timeout=MINERU_TIMEOUT,
        )
        resp.raise_for_status()

    def _poll_result(self, batch_id: str) -> dict:
        """轮询解析结果。

        Args:
            batch_id: 批次 ID

        Returns:
            解析结果字典
        """
        for attempt in range(MINERU_MAX_POLL):
            try:
                resp = self._session.get(
                    f"{MINERU_API_V4}/extract-results/batch/{batch_id}",
                    timeout=30,
                )
                resp.raise_for_status()
                body = resp.json()

                if body.get("code") != 0:
                    logger.warning(
                        "MinerU poll error (attempt %d/%d): %s",
                        attempt + 1, MINERU_MAX_POLL, body.get("msg", ""),
                    )
                    time.sleep(MINERU_POLL_INTERVAL)
                    continue

                data = body.get("data", {})
                extract_results = data.get("extract_result", [])
                if not extract_results:
                    time.sleep(MINERU_POLL_INTERVAL)
                    continue

                result = extract_results[0]
                state = result.get("state", "")
                logger.debug(
                    "MinerU state=%s (attempt %d/%d)",
                    state, attempt + 1, MINERU_MAX_POLL,
                )

                if state == "done":
                    return result
                elif state == "failed":
                    raise RuntimeError(
                        f"MinerU parse failed: {result.get('err_msg', 'Unknown error')}"
                    )

            except requests.Timeout:
                logger.debug("MinerU poll timeout (attempt %d/%d)", attempt + 1, MINERU_MAX_POLL)

            time.sleep(MINERU_POLL_INTERVAL)

        raise TimeoutError(
            f"MinerU parse timed out after {MINERU_MAX_POLL * MINERU_POLL_INTERVAL}s"
        )

    def _parse_result(self, result: dict) -> list[Document]:
        """解析 MinerU 返回的结果。

        MinerU 返回的结果包含 full_zip_url，下载后解析其中内容。

        Args:
            result: MinerU API 返回的解析结果

        Returns:
            Document 列表
        """
        full_zip_url = result.get("full_zip_url", "")
        if not full_zip_url:
            # 尝试从 markdown_url 获取
            md_url = result.get("markdown_url", "")
            if md_url:
                return self._parse_markdown_url(md_url)
            logger.warning("No result URL in MinerU response: %s", result)
            return [self._empty_doc("No result URL returned")]

        return self._parse_zip_url(full_zip_url)

    def _parse_zip_url(self, zip_url: str) -> list[Document]:
        """下载并解析 MinerU 返回的 ZIP 结果文件。

        Args:
            zip_url: ZIP 文件的下载 URL

        Returns:
            Document 列表
        """
        import zipfile

        logger.info("Downloading MinerU result from %s", zip_url)
        resp = self._session.get(zip_url, timeout=MINERU_TIMEOUT)
        resp.raise_for_status()

        documents = []
        with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
            # 查找 content_list.json 或 markdown 文件
            content_list = None
            md_content = None

            for name in zf.namelist():
                if name.endswith("_content_list.json") or name.endswith("content_list.json"):
                    content_list = json.loads(zf.read(name))
                elif name.endswith(".md"):
                    if md_content is None:
                        md_content = ""
                    md_content += zf.read(name).decode("utf-8") + "\n\n---\n\n"

            if content_list:
                return self._parse_content_list(content_list)
            elif md_content:
                return [Document(
                    page_content=md_content.strip(),
                    content_type="text",
                    metadata={
                        "source": self.source_name,
                        "parser": "mineru",
                    },
                )]

        logger.warning("No parseable content found in MinerU ZIP result")
        return [self._empty_doc("No parseable content in ZIP")]

    def _parse_content_list(self, content_list: list[dict]) -> list[Document]:
        """解析 MinerU 的 content_list.json 格式。

        MinerU 的 content_list.json 包含文档的结构化内容块，
        每个块有 type、text、bbox 等字段。

        Args:
            content_list: content_list.json 的内容

        Returns:
            Document 列表
        """
        documents = []
        text_buffer = []

        for item in content_list:
            block_type = item.get("type", "text")
            text = item.get("text", "")

            if block_type == "table":
                # 有表格时，先 flush 文本缓冲区
                if text_buffer:
                    full_text = "\n".join(text_buffer)
                    documents.append(Document(
                        page_content=full_text,
                        content_type="text",
                        metadata={"source": self.source_name, "parser": "mineru"},
                    ))
                    text_buffer = []

                # 表格单独作为一个 Document
                table_body = item.get("table_body", "")
                table_caption = "\n".join(item.get("table_caption", []))
                table_html = (
                    f"{table_caption}\n{table_body}" if table_caption else table_body
                )
                if table_html.strip():
                    documents.append(Document(
                        page_content=table_html,
                        content_type="table",
                        metadata={"source": self.source_name, "parser": "mineru"},
                    ))

            elif block_type == "image":
                if text_buffer:
                    full_text = "\n".join(text_buffer)
                    documents.append(Document(
                        page_content=full_text,
                        content_type="text",
                        metadata={"source": self.source_name, "parser": "mineru"},
                    ))
                    text_buffer = []

                img_caption = "\n".join(item.get("image_caption", []))
                vlm_desc = item.get("vlm_description", "")
                img_text = img_caption
                if vlm_desc:
                    img_text = f"{img_caption}\n{vlm_description}" if img_caption else vlm_desc
                if img_text.strip():
                    documents.append(Document(
                        page_content=img_text,
                        content_type="figure",
                        metadata={"source": self.source_name, "parser": "mineru"},
                    ))

            elif block_type in ("text", "equation", "code", "list"):
                text_buffer.append(text)

            # header/footer/page_number/discarded 跳过

        # flush 剩余的文本缓冲区
        if text_buffer:
            full_text = "\n".join(text_buffer)
            documents.append(Document(
                page_content=full_text,
                content_type="text",
                metadata={"source": self.source_name, "parser": "mineru"},
            ))

        return documents if documents else [self._empty_doc("Empty content list")]

    def _parse_markdown_url(self, md_url: str) -> list[Document]:
        """从 Markdown URL 下载并解析内容。"""
        resp = self._session.get(md_url, timeout=MINERU_TIMEOUT)
        resp.raise_for_status()
        content = resp.text
        if content.strip():
            return [Document(
                page_content=content,
                content_type="text",
                metadata={"source": self.source_name, "parser": "mineru"},
            )]
        return [self._empty_doc("Empty markdown content")]

    def _empty_doc(self, reason: str) -> Document:
        return Document(
            page_content="",
            content_type="text",
            metadata={
                "source": self.source_name,
                "parser": "mineru",
                "error": reason,
            },
        )

    @staticmethod
    def _check_response(resp: requests.Response):
        """检查 API 响应是否成功。"""
        try:
            body = resp.json()
        except json.JSONDecodeError:
            resp.raise_for_status()
            return

        if body.get("code") != 0:
            raise RuntimeError(
                f"MinerU API error: {body.get('msg', 'Unknown error')} "
                f"(code={body.get('code')})"
            )


def get_mineru_extractor(
    file_path: str | Path,
    source_name: str | None = None,
    api_key: str | None = None,
) -> MinerUPdfExtractor:
    """获取 MinerU 解析器实例。"""
    return MinerUPdfExtractor(
        file_path=file_path,
        source_name=source_name,
        api_key=api_key,
    )