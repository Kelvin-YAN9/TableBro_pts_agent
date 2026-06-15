# 🤖 钉钉 AI 智能机器人

> 集成 **PTS 工时系统** + **代码审查** + **Shell 命令** + **文件操作** 的钉钉 AI 机器人。通过钉钉对话即可完成日常开发任务。

---

## 功能

| 功能 | 说明 |
|------|------|
| 🚀 **Stream 模式** | WebSocket 长连接，无需公网 IP |
| 🤖 **多后端支持** | Claude、GPT、第三方中转站、Ollama |
| 💻 **Shell 命令** | 安全执行系统命令（git、npm、python3 等） |
| 📄 **文件操作** | 读取、写入、列出文件，路径隔离 |
| 🔧 **Claude Code** | 执行 /skill、/code-review 等技能 |
| ⏰ **PTS 工时系统** | 查询/填写工时、查看工单、交付列表 |

---

## 快速开始

### 1. 安装依赖

```bash
npm install
cd scripts/pts
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
```

### 2. 配置环境变量

```bash
cp .env.example .env
# 编辑 .env 填入配置
```

### 3. 配置 PTS（可选）

```bash
cp scripts/pts/pts_config.example.json scripts/pts/pts_config.json
# 编辑填入你的 PTS API 令牌
```

### 4. 启动

```bash
npm run dev   # 开发模式
npm start     # 生产模式
```

---

## 钉钉使用示例

```
👤 查询今天的工时
🤖 [调用 PTS] 今天暂无工时记录

👤 在智谱项目上填写8小时工时，备注：开发工作
🤖 [调用 PTS] ✅ 工时已提交

👤 code review 最近的改动
🤖 [调用 Claude Code] 🔍 正在审查代码变更...

👤 列出当前目录文件
🤖 [调用 Shell] src/ dist/ package.json README.md
```

---

## 项目结构

```
dingtalk-ai-bot/
├── src/                    # 钉钉机器人核心
├── scripts/pts/            # PTS CLI 工具
├── package.json
├── tsconfig.json
└── README.md
```

---

## License

MIT