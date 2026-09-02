# Qianzhi RPA Worker

受控执行 `agent-browser` 的独立运行时。它不启动本地Chrome，只接受Backend下发的Steel WebSocket CDP地址，并只开放固定浏览动作。

安全边界：内部Bearer Token、CDP主机白名单、域名白名单、固定命令映射、无Shell、输入/输出大小限制、超时、取消和非root用户。

基础设施链路通过自动化测试与部署验收验证 Steel Session、远程 CDP、agent-browser 快照、关闭和会话释放；历史一次性烟测脚本已在验收完成后移除。
