# RAGFlow model provider assets

The files in this directory are copied from the bundled `reference-projects/ragflow` source tree so the model settings page uses the same provider artwork as RAGFlow.

- `iconfont.js`: `reference-projects/ragflow/web/public/iconfont.js`
- `model-icons/*.svg`: `reference-projects/ragflow/web/src/assets/svg/llm/*.svg`
- `model-catalog.json`: Qianzhi's checked-in built-in model preset catalog.
  It is deployed as a same-origin frontend asset; only the LLM,
  text-embedding, and rerank entries supported by Qianzhi's current runtime
  are included.

They remain subject to the license and notices shipped with the bundled RAGFlow reference project.
