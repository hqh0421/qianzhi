# Qianzhi RPA Worker

受控执行 `agent-browser` 的独立运行时。它不启动本地Chrome，只接受Backend下发的Steel WebSocket CDP地址，并只开放固定浏览动作。

安全边界：内部Bearer Token、CDP主机白名单、域名白名单、固定命令映射、无Shell、输入/输出大小限制、超时、取消和非root用户。

开发环境启动后运行 `scripts/rpa-smoke.ps1`，验证Steel Session、远程CDP、agent-browser快照、关闭和会话释放的完整基础设施链路。
