"""Built-in model provider catalog aligned with the local RAGFlow reference.

Runtime-executable capabilities are still LLM, text embedding and rerank. The
media generation types (image-generation / video-generation / tts) are exposed
for configuration only, so workspaces can pre-register media models and agents
can reference a stable type taxonomy; their execution protocol (async task
submit/poll/artifact) ships together with the media generation nodes.
Providers that use a non OpenAI-compatible native protocol can still be
connected through a compatible gateway or a full request URL configured by the
workspace.
"""

from __future__ import annotations

# Types with a live execution path in the current runtime.
CHAT_MODEL_TYPES: tuple[str, ...] = ("llm", "text-embedding", "rerank")
# Media generation types: configurable now, executable once the media
# generation protocol lands (AI 影视生产 PRD 期二需求一).
MEDIA_MODEL_TYPES: tuple[str, ...] = ("image-generation", "video-generation", "tts")
ALL_MODEL_TYPES: tuple[str, ...] = CHAT_MODEL_TYPES + MEDIA_MODEL_TYPES


def _provider(
    name: str,
    short_label: str,
    supported_types: tuple[str, ...],
    credential_base_url: str,
    docs_url: str,
    vendor: str = "openai-compatible",
) -> dict[str, object]:
    return {
        "name": name,
        "description": "RAGFlow 同步供应商入口；可配置官方 API、兼容网关或私有部署地址。",
        "shortLabel": short_label,
        "vendor": vendor,
        "supportedTypes": list(supported_types),
        "credentialBaseUrl": credential_base_url,
        "credentialFullUrl": False,
        "docsUrl": docs_url,
    }


DEFAULT_PROVIDER_META: dict[str, dict[str, object]] = {
    "openai": _provider("OpenAI", "O", ("llm", "text-embedding", "image-generation", "tts"), "https://api.openai.com/v1", "https://platform.openai.com/docs", "openai"),
    "anthropic": _provider("Anthropic (Claude)", "A", ("llm",), "https://api.anthropic.com", "https://docs.anthropic.com", "anthropic"),
    "gemini": _provider("Gemini", "G", ("llm", "text-embedding", "image-generation"), "https://generativelanguage.googleapis.com/v1beta/openai", "https://ai.google.dev/gemini-api/docs/openai"),
    "deepseek": _provider("DeepSeek", "D", ("llm",), "https://api.deepseek.com/v1", "https://api-docs.deepseek.com"),
    "moonshot": _provider("Moonshot", "M", ("llm",), "https://api.moonshot.cn/v1", "https://platform.moonshot.cn/docs"),
    "fastembed": _provider("FastEmbed", "FE", ("text-embedding",), "", "https://qdrant.github.io/fastembed/"),
    "builtin": _provider("Builtin", "BI", ("text-embedding",), "", "https://github.com/infiniflow/ragflow"),
    "tongyi-qianwen": _provider("Tongyi-Qianwen", "Q", ("llm", "text-embedding", "rerank", "image-generation", "tts"), "https://dashscope.aliyuncs.com/compatible-mode/v1", "https://help.aliyun.com/zh/model-studio"),
    "zhipu-ai": _provider("ZHIPU-AI", "Z", ("llm", "text-embedding", "image-generation", "video-generation"), "https://open.bigmodel.cn/api/paas/v4", "https://open.bigmodel.cn/dev/api"),
    "xai": _provider("xAI", "x", ("llm",), "https://api.x.ai/v1", "https://docs.x.ai"),
    "mistral": _provider("Mistral", "Mi", ("llm", "text-embedding"), "https://api.mistral.ai/v1", "https://docs.mistral.ai"),
    "azure-openai": _provider("Azure-OpenAI", "Az", ("llm", "text-embedding"), "", "https://learn.microsoft.com/azure/ai-services/openai"),
    "bedrock": _provider("Bedrock", "B", ("llm", "text-embedding"), "", "https://docs.aws.amazon.com/bedrock"),
    "groq": _provider("Groq", "Gq", ("llm",), "https://api.groq.com/openai/v1", "https://console.groq.com/docs"),
    "openrouter": _provider("OpenRouter", "OR", ("llm",), "https://openrouter.ai/api/v1", "https://openrouter.ai/docs"),
    "localai": _provider("LocalAI", "LA", ("llm", "text-embedding"), "http://localhost:8080/v1", "https://localai.io"),
    "lm-studio": _provider("LM-Studio", "LM", ("llm", "text-embedding"), "http://localhost:1234/v1", "https://lmstudio.ai/docs"),
    "vllm": _provider("VLLM", "VL", ("llm", "text-embedding"), "http://localhost:8000/v1", "https://docs.vllm.ai"),
    "xinference": _provider("Xinference", "Xi", ("llm", "text-embedding", "rerank"), "http://localhost:9997/v1", "https://inference.readthedocs.io"),
    "modelscope": _provider("ModelScope", "MS", ("llm", "text-embedding", "rerank"), "", "https://modelscope.cn/docs"),
    "volcengine": _provider("VolcEngine", "V", ("llm", "text-embedding", "image-generation", "video-generation", "tts"), "https://ark.cn-beijing.volces.com/api/v3", "https://www.volcengine.com/docs/82379"),
    "baichuan": _provider("BaiChuan", "BC", ("llm", "text-embedding"), "", "https://platform.baichuan-ai.com/docs"),
    "jina": _provider("Jina", "J", ("text-embedding", "rerank"), "https://api.jina.ai/v1", "https://jina.ai/embeddings"),
    "minimax": _provider("MiniMax", "MM", ("llm", "video-generation", "tts"), "https://api.minimaxi.com/v1", "https://platform.minimaxi.com/document"),
    "nvidia": _provider("NVIDIA", "N", ("llm", "text-embedding", "rerank"), "https://integrate.api.nvidia.com/v1", "https://build.nvidia.com/explore/discover"),
    "cohere": _provider("Cohere", "C", ("llm", "text-embedding", "rerank"), "https://api.cohere.com/compatibility/v1", "https://docs.cohere.com"),
    "togetherai": _provider("TogetherAI", "T", ("llm", "text-embedding", "rerank"), "https://api.together.xyz/v1", "https://docs.together.ai"),
    "upstage": _provider("Upstage", "U", ("llm", "text-embedding"), "https://api.upstage.ai/v1", "https://console.upstage.ai/docs"),
    "novitaai": _provider("NovitaAI", "Nv", ("llm", "text-embedding"), "https://api.novita.ai/openai", "https://novita.ai/docs"),
    "siliconflow": _provider("SILICONFLOW", "SF", ("llm", "text-embedding", "rerank"), "https://api.siliconflow.cn/v1", "https://docs.siliconflow.cn"),
    "siliconflow-intl": _provider("siliconflow_intl", "SFI", ("llm", "text-embedding", "rerank"), "https://api.siliconflow.com/v1", "https://docs.siliconflow.com"),
    "ppio": _provider("PPIO", "P", ("llm",), "https://api.ppinfra.com/v3/openai", "https://ppio.com/docs"),
    "replicate": _provider("Replicate", "R", ("llm", "text-embedding"), "https://api.replicate.com", "https://replicate.com/docs"),
    "tencent-hunyuan": _provider("Tencent Hunyuan", "TH", ("llm",), "https://api.hunyuan.cloud.tencent.com/v1", "https://cloud.tencent.com/document/product/1729"),
    "xunfei-spark": _provider("XunFei Spark", "XF", ("llm",), "", "https://www.xfyun.cn/doc/spark"),
    "baiduyiyan": _provider("BaiduYiyan", "BY", ("llm", "text-embedding"), "", "https://cloud.baidu.com/doc/WENXINWORKSHOP"),
    "voyage-ai": _provider("Voyage AI", "Vo", ("text-embedding", "rerank"), "https://api.voyageai.com/v1", "https://docs.voyageai.com"),
    "huggingface": _provider("HuggingFace", "HF", ("llm", "text-embedding", "rerank"), "", "https://huggingface.co/docs/api-inference"),
    "gpustack": _provider("GPUStack", "GS", ("llm", "text-embedding", "rerank"), "", "https://docs.gpustack.ai"),
    "gitee-ai": _provider("GiteeAI", "GA", ("llm", "text-embedding", "rerank"), "https://ai.gitee.com/v1", "https://ai.gitee.com/docs"),
    "deepinfra": _provider("DeepInfra", "DI", ("llm", "text-embedding"), "https://api.deepinfra.com/v1/openai", "https://deepinfra.com/docs"),
    "ai-302": _provider("302.AI", "302", ("llm", "text-embedding", "rerank", "image-generation", "video-generation", "tts"), "https://api.302.ai/v1", "https://302.ai"),
    "cometapi": _provider("CometAPI", "Co", ("llm", "text-embedding"), "https://api.cometapi.com/v1", "https://api.cometapi.com/docs"),
    "deerapi": _provider("DeerAPI", "De", ("llm", "text-embedding"), "https://api.deerapi.com/v1", "https://deerapi.com"),
    "jiekou-ai": _provider("Jiekou.AI", "JK", ("llm", "text-embedding", "rerank"), "https://api.jiekou.ai/openai", "https://jiekou.ai"),
    "n1n": _provider("n1n", "N1", ("llm",), "https://api.n1n.ai/v1", "https://n1n.ai"),
    "longcat": _provider("LongCat", "LC", ("llm",), "https://api.longcat.chat/openai", "https://longcat.chat"),
    "tokenpony": _provider("TokenPony", "TP", ("llm",), "https://ragflow.vip-api.tokenpony.cn/v1", "https://tokenpony.cn"),
    "stepfun": _provider("StepFun", "S", ("llm",), "https://api.stepfun.com/v1", "https://platform.stepfun.com/docs"),
    "astraflow": _provider("Astraflow", "As", ("llm", "text-embedding"), "https://api-us-ca.umodelverse.ai/v1", "https://astraflow.ucloud-global.com"),
    "astraflow-cn": _provider("Astraflow-CN", "AC", ("llm", "text-embedding"), "https://api.modelverse.cn/v1", "https://astraflow.ucloud.cn"),
    "avian": _provider("Avian", "Av", ("llm",), "", "https://avian.io"),
    "futurmix": _provider("FuturMix", "FM", ("llm", "text-embedding", "rerank"), "https://futurmix.ai/v1", "https://futurmix.ai"),
    "ragcon": _provider("RAGcon", "RC", ("llm", "text-embedding", "rerank"), "", "https://github.com/infiniflow/ragflow"),
    "xiaomi": _provider("Xiaomi", "XM", ("llm",), "https://api.xiaomimimo.com/v1", "https://platform.xiaomimimo.com"),
    "new-api": _provider("New API", "NA", ("llm", "text-embedding", "rerank", "image-generation", "video-generation", "tts"), "", "https://github.com/QuantumNous/new-api"),
    "ollama": _provider("Ollama", "Ol", ("llm", "text-embedding"), "http://localhost:11434/v1", "https://ollama.com/library", "ollama"),
    "openai-compatible": _provider("OpenAI-API-Compatible", "API", ("llm", "text-embedding", "rerank", "image-generation", "video-generation", "tts"), "", "https://platform.openai.com/docs/api-reference"),
    "perplexity": _provider("Perplexity", "Pe", ("text-embedding",), "https://api.perplexity.ai", "https://docs.perplexity.ai"),
    "google-cloud": _provider("Google Cloud", "GC", ("llm", "text-embedding"), "", "https://cloud.google.com/vertex-ai/generative-ai/docs"),
    # 以下为 models.dev 市场源中升一级的官方厂商/云平台（v2.9.1 增补）；
    # 聚合器/中转站不收录，接入走 openai-compatible 通用供应商
    "qiniu-ai": _provider(
        "七牛云 AI",
        "QN",
        ("llm", "image-generation", "video-generation"),
        "https://api.qnaigc.com/v1",
        "https://developer.qiniu.com/aitokenapi",
        "qiniu-ai",
    ),
    "nearai": _provider(
        "NEAR AI Cloud",
        "NAC",
        ("llm", "text-embedding", "rerank", "image-generation"),
        "https://cloud-api.near.ai/v1",
        "https://docs.near.ai/",
        "nearai",
    ),
    "cloudflare-workers-ai": _provider(
        "Cloudflare Workers AI",
        "CF",
        ("llm",),
        # Workers AI 的 OpenAI 兼容路径含账号 ID 段；开启完整地址后填
        # https://api.cloudflare.com/client/v4/accounts/<ACCOUNT_ID>/ai/v1
        "https://api.cloudflare.com/client/v4",
        "https://developers.cloudflare.com/workers-ai/models/",
        "cloudflare-workers-ai",
    ),
    "chutes": _provider(
        "Chutes",
        "Cu",
        ("llm",),
        "https://llm.chutes.ai/v1",
        "https://llm.chutes.ai/v1/models",
        "chutes",
    ),
    "byteplus": _provider(
        "BytePlus ModelArk (火山国际)",
        "BP",
        ("llm",),
        "https://ark.ap-southeast.bytepluses.com/api/v3",
        "https://docs.byteplus.com/en/docs/ModelArk/1529329",
        "byteplus",
    ),
    "sambanova": _provider(
        "SambaNova",
        "SN",
        ("llm",),
        "https://api.sambanova.ai/v1",
        "https://docs.sambanova.ai/cloud/docs/get-started/supported-models",
        "sambanova",
    ),
    "ai21": _provider(
        "AI21 (Jamba)",
        "A21",
        ("llm",),
        "https://api.ai21.com/studio/v1",
        "https://docs.ai21.com/docs/jamba-foundation-models",
        "ai21",
    ),
}
