# 后端独立运行时

`backend/runtimes/` 存放与主 FastAPI API 同属后端体系、但需要独立进程、依赖和镜像的运行时。

当前目录：

- `skill_runner/`：执行工作区可执行 Skill。它拥有独立 `pyproject.toml`、Dockerfile、测试和示例，不应被主 API 进程直接导入或打入主 API 镜像。
- `rpa_worker/`：执行受控 `agent-browser` 命令，只通过远程CDP连接Steel，不接受用户脚本或任意Shell。

约束：

- 主 API 业务代码仍位于 `backend/app/`。
- 独立运行时之间不共享虚拟环境或容器凭据。
- API 与运行时通过版本化内部协议通信。
- 每个运行时必须自带镜像构建文件、配置、测试和安全边界说明。
