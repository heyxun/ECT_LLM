# ECT_LLM

FastAPI + Uvicorn 统一工程脚手架项目

## 项目简介

本项目是基于 FastAPI 和 Uvicorn 的 LLM 应用服务，提供统一的 API 接口用于处理大语言模型相关的任务。项目集成了 DeepSeek API，支持中文↔英文翻译和智能文本摘要功能。项目采用现代化的 Python 开发最佳实践，包含完整的代码质量保证、CI/CD 流程和可观测性支持。

## 快速开始

### 环境要求
- Python ≥ 3.11
- git, make, curl

### 安装和运行

```bash
# 1. 克隆项目
git clone <repository-url>
cd ECT_LLM

# 2. 创建虚拟环境
python -m venv .venv
source .venv/bin/activate  # Linux/Mac
# 或 .venv\Scripts\activate  # Windows

# 3. 安装依赖
make install
# 或手动安装
# pip install -r requirements.txt

# 4. 配置环境变量
cp .env.example .env
# 编辑 .env 文件，至少需要配置 DEEPSEEK_API_KEY

# 5. 启动开发服务器
make dev
# 或
uvicorn src.app.main:app --reload

# 6. 访问 API 文档
# 浏览器打开: http://localhost:8000/docs
```

### 测试和质量检查

```bash
# 运行测试
make test

# 代码格式化
make fmt

# 代码检查
make lint
```

## 项目结构

```
ECT_LLM/
├── src/app/           # 应用核心代码
├── tests/             # 测试代码
├── configs/           # 配置文件
├── scripts/           # 脚本文件
├── docs/              # 文档
└── .github/workflows/ # CI 工作流
```

## API 端点

### 健康检查
- `GET /health` - 服务健康状态检查
- `GET /` - 服务根信息

### 核心功能端点
- `GET /v1/functions` - 获取支持的功能列表
- `POST /v1/tasks/{function}/{task_id}` - 提交异步任务
- `POST /v1/stream` - 订阅任务结果流（Server-Sent Events）

### DeepSeek 功能
- **翻译服务**:
  - `zh2en`: 中文到英文翻译
  - `en2zh`: 英文到中文翻译
- **文本摘要**:
  - 支持多种输出格式（项目符号、段落、JSON结构化）
  - 自动语言检测，输出语言与输入语言匹配

### 使用示例

#### 1. 获取功能列表
```bash
curl -X GET "http://localhost:8000/v1/functions"
```

#### 2. 提交翻译任务
```bash
# 生成任务 ID
TASK_ID="tsk_$(python -c "import ulid2; print(ulid2.generate_ulid_as_base32())")"

# 提交中文到英文翻译任务
curl -X POST "http://localhost:8000/v1/tasks/zh2en/$TASK_ID" \
  -H "Content-Type: application/json" \
  -d '{"input": "你好世界，这是一个测试。"}'
```

#### 3. 提交摘要任务
```bash
# 生成任务 ID
TASK_ID="tsk_$(python -c "import ulid2; print(ulid2.generate_ulid_as_base32())")"

# 提交文本摘要任务
curl -X POST "http://localhost:8000/v1/tasks/summarize/$TASK_ID" \
  -H "Content-Type: application/json" \
  -d '{
    "input": "人工智能是计算机科学的一个分支...",
    "options": {
      "format": "bullets",
      "length": "short"
    }
  }'
```

#### 4. 订阅流式结果
```bash
# 订阅任务结果的 Server-Sent Events
curl -X POST "http://localhost:8000/v1/stream" \
  -H "Content-Type: application/json" \
  -H "Accept: text/event-stream" \
  -d '{"taskId": "tsk_01K82MQ7ACRGSCG6ZNJYJV5J02"}' \
  --no-buffer
```

#### 5. 完整工作流程示例
```bash
# 1. 获取功能列表
curl -X GET "http://localhost:8000/v1/functions"

# 2. 生成任务 ID并提交任务
TASK_ID="tsk_$(python -c "import ulid2; print(ulid2.generate_ulid_as_base32())")"

# 3. 提交任务并立即订阅流式结果
{
  curl -X POST "http://localhost:8000/v1/tasks/en2zh/$TASK_ID" \
    -H "Content-Type: application/json" \
    -d '{"input": "Hello world, this is a test."}';

  curl -X POST "http://localhost:8000/v1/stream" \
    -H "Content-Type: application/json" \
    -H "Accept: text/event-stream" \
    -d "{\"taskId\": \"$TASK_ID\"}" \
  --no-buffer;
}
```

- 更多命令行示例可参考 `docs/api_examples.md`。

### 请求追踪
所有请求都会自动添加 `X-Request-Id` 响应头，用于请求追踪和调试。

## 开发计划

### ✅ 第一阶段：项目基础与环境准备 (已完成)
- [x] FastAPI + Uvicorn 工程脚手架
- [x] 配置管理和环境变量
- [x] 结构化日志和请求追踪
- [x] 代码质量工具配置
- [x] CI/CD 基础流程

### ✅ 第二阶段：协议与数据模型落地 (已完成)
- [x] 请求/响应 Schema 定义与验证
- [x] tsk_/req_ ULID ID 校验系统
- [x] 统一响应包装和错误处理
- [x] 函数元数据模型
- [x] GET /v1/functions 端点
- [x] 52 个单元测试覆盖

### ✅ 第三阶段：任务队列与并发执行框架 (已完成)
- [x] TaskManager 任务队列与状态管理
- [x] TaskWorker 并发 Worker 池
- [x] 执行超时与错误处理机制
- [x] ExpirySweeper TTL 自动清理
- [x] 任务生命周期 pending → running → succeeded/failed
- [x] 队列容量限制与并发控制
- [x] 74 个单元测试覆盖

### ✅ 第四阶段：DeepSeek API 集成 (已完成)
- [x] DeepSeek API 客户端封装 (httpx + 重试逻辑)
- [x] 中文 ↔ 英文翻译功能 (zh2en, en2zh)
- [x] 智能文本摘要功能 (多格式输出支持)
- [x] 提示词工程和语言自动检测
- [x] 全面错误处理和异常管理
- [x] JSON 结构化输出验证
- [x] 配置化部署和环境变量管理
- [x] 完整测试覆盖和文档
- [x] Server-Sent Events (SSE) 流式处理支持
- [x] 智能重试机制和错误恢复
- [x] 连接池优化和性能调优
- [x] SSE 解析器和流式响应处理

### ✅ 第五阶段：API 路由实现 (已完成)
- [x] 路由结构搭建和版本管理
- [x] GET /v1/functions 功能列表端点
- [x] POST /v1/tasks/{function}/{id} 任务提交端点
- [x] POST /v1/stream 流式订阅端点
- [x] 依赖注入和错误处理集成
- [x] 全面的路由测试覆盖
- [x] 统一响应格式和状态码处理

详见 [docs/architecture.md](docs/architecture.md) 和开发计划文档

## 流式输出功能

本项目提供完整的 Server-Sent Events (SSE) 流式输出支持，实现实时的任务进度跟踪和结果流式传输。

### 流式事件类型

- **info**: 状态更新事件（waiting, running, completed）
- **data**: 数据内容事件，包含函数执行的增量输出
- **done**: 完成信号事件，包含可选的token使用信息或最终状态
- **error**: 错误事件，包含错误代码和详细信息
- **心跳**: 每15秒发送一次保持连接活跃

### 重连支持

流式API支持对已完成任务的重连订阅：

- **断线重连**: 如果连接在任务执行过程中断开，可以重新订阅同一taskId继续获取结果
- **已完成任务**: 对于状态为succeeded或failed的任务，重连时会立即返回缓存的完整结果或错误信息，并发送最终的done事件
- **容错机制**: 这种设计确保客户端即使在网络不稳定的情况下也能可靠地获取最终结果

### 流式输出使用示例

#### JavaScript/浏览器客户端
```javascript
const response = await fetch('/v1/stream', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ taskId: 'tsk_1234567890ABCDEFGHJKMNPQRST' })
});

const reader = response.body.getReader();
const decoder = new TextDecoder();

while (true) {
  const { done, value } = await reader.read();
  if (done) break;

  const text = decoder.decode(value);
  // 处理SSE事件...
}
```

#### Python客户端
```python
import requests
import sseclient

response = requests.post('/v1/stream', json={'taskId': 'tsk_123...'}, stream=True)
client = sseclient.SSEClient(response)

for event in client.events():
    if event.event == 'data':
        print(f"Content: {json.loads(event.data)['content']}")
    elif event.event == 'done':
        print("Stream completed!")
        break
```

更多详细示例请参考 [docs/streaming.md](docs/streaming.md)。

### 演示脚本

- `demo_stream.py` - DeepSeek流式处理演示
- `demo_stream_api.py` - 完整的流式API客户端演示

## 技术特性

- **类型安全**: 使用 Pydantic 进行配置和数据验证
- **可观测性**: 结构化 JSON 日志 + ULID 请求追踪
- **代码质量**: Ruff + Black + Pytest 自动化质量保证
- **现代化**: Python 3.11+ 异步编程最佳实践
- **AI 集成**: DeepSeek API 集成，支持翻译和摘要功能
- **流式处理**: Server-Sent Events (SSE) 实时响应支持
- **高性能**: HTTP 连接池、异步处理、智能重试机制
- **容器就绪**: 支持 Docker 部署（后续阶段）

## 贡献指南

1. Fork 项目
2. 创建特性分支 (`git checkout -b feature/amazing-feature`)
3. 提交更改 (`git commit -m 'Add some amazing feature'`)
4. 推送到分支 (`git push origin feature/amazing-feature`)
5. 打开 Pull Request

确保所有检查通过：
```bash
make lint    # 代码检查
make fmt     # 代码格式化
make test    # 运行测试
```
