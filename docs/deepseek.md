# DeepSeek API 集成

## 概述

本文档描述了 ECT LLM API v1 的 DeepSeek API 集成实现，包括翻译服务、文本摘要、错误处理和性能优化等功能。

## 功能特性

### 支持的功能
- **zh2en**: 中文到英文翻译
- **en2zh**: 英文到中文翻译
- **summarize**: 文本摘要（支持多种格式）
  - `bullets`: 项目符号格式
  - `paragraph`: 段落格式
  - `title_and_paragraph`: 标题加段落格式
  - `json_struct`: JSON 结构化格式

### 技术特性
- **异步处理**: 全异步架构，支持高并发
- **智能重试**: 指数退避重试机制
- **连接池**: HTTP 连接池优化性能
- **错误处理**: 全面的错误分类和处理
- **语言检测**: 自动检测输入语言并匹配输出语言
- **流式处理**: Server-Sent Events (SSE) 支持实时响应
- **SSE解析**: 专门的事件解析器处理流式数据
- **取消支持**: 支持请求取消和资源清理

## 系统架构

### 核心组件

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   API Layer     │───▶│   TaskWorker    │───▶│ DeepSeek Executor│
│  (FastAPI)      │    │                 │    │                 │
└─────────────────┘    └─────────────────┘    └─────────────────┘
                                                       │
                                                       ▼
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Task Queue    │◀───│   TaskManager   │    │  DeepSeek Client│
│                  │    │                 │    │                 │
└─────────────────┘    └─────────────────┘    └─────────────────┘
                                                       │
                                                       ▼
                                              ┌─────────────────┐
                                              │ DeepSeek API    │
                                              │                 │
                                              └─────────────────┘
```

### 组件说明

#### DeepSeekClient
- HTTP 客户端包装器
- 连接池管理（5 keepalive, 10 max connections）
- 自动重试机制（3次，指数退避）
- 超时控制（默认30秒）
- 支持流式和非流式响应

#### DeepSeekExecutor
- 业务逻辑处理层
- 提示词构造和优化
- 响应格式化
- JSON 结构验证
- 语言自动检测

#### PromptConstructor
- 智能提示词生成
- 多语言支持
- 格式化指令构建
- 长度控制逻辑

#### SSEParser
- Server-Sent Events 解析器
- 增量内容提取
- 完成信号检测
- 错误事件处理

## 配置管理

### 环境变量

```bash
# 必需配置
DEEPSEEK_API_KEY=your_deepseek_api_key_here

# 可选配置
DEEPSEEK_API_BASE=https://api.deepseek.com/v1  # API 基础 URL
MODEL_NAME=deepseek-chat                        # 模型名称
TIMEOUT_MS=30000                               # 请求超时（毫秒）
```

### 配置文件

配置通过 Pydantic Settings 管理，位于 `configs/settings.py`：

```python
class Settings(BaseSettings):
    # DeepSeek API Configuration
    deepseek_api_key: str = Field(..., alias="DEEPSEEK_API_KEY")
    deepseek_api_base: str = Field(
        default="https://api.deepseek.com/v1", alias="DEEPSEEK_API_BASE"
    )
    model_name: str = Field(default="deepseek-chat", alias="MODEL_NAME")

    # Retry Configuration
    max_retries: int = Field(default=3, alias="MAX_RETRIES")
    retry_backoff_factor: float = Field(default=1.0, alias="RETRY_BACKOFF_FACTOR")

    # Timeout Configuration
    timeout_ms: int = Field(default=30000, alias="TIMEOUT_MS")
```

## API 使用

### 翻译服务

#### 中文到英文翻译
```bash
curl -X POST "http://localhost:8000/v1/functions" \
  -H "Content-Type: application/json" \
  -d '{
    "function": "zh2en",
    "input": "你好世界，这是一个测试。",
    "options": null
  }'
```

**响应示例**:
```json
{
  "task_id": "tsk_01K826359K0WJW3RBETNYVP16Z",
  "status": "succeeded",
  "result": "Hello world, this is a test."
}
```

#### 英文到中文翻译
```bash
curl -X POST "http://localhost:8000/v1/functions" \
  -H "Content-Type: application/json" \
  -d '{
    "function": "en2zh",
    "input": "Hello world, this is a test.",
    "options": null
  }'
```

### 文本摘要

#### 基本摘要
```bash
curl -X POST "http://localhost:8000/v1/functions" \
  -H "Content-Type: application/json" \
  -d '{
    "function": "summarize",
    "input": "长文本内容...",
    "options": {
      "format": "paragraph",
      "length": "medium"
    }
  }'
```

#### JSON 结构化摘要
```bash
curl -X POST "http://localhost:8000/v1/functions" \
  -H "Content-Type: application/json" \
  -d '{
    "function": "summarize",
    "input": "长文本内容...",
    "options": {
      "format": "json_struct",
      "length": "short"
    }
  }'
```

**JSON 响应示例**:
```json
{
  "task_id": "tsk_01K826359K0WJW3RBETNYVP16Z",
  "status": "succeeded",
  "result": "{\"title\":\"AI技术摘要\",\"summary\":\"人工智能技术在各个领域都有重要应用...\"}"
}
```

## 错误处理

### 错误类型

| 错误类型 | 描述 | HTTP状态码 |
|---------|------|-----------|
| `APITimeout` | DeepSeek API 请求超时 | 500 |
| `APIError` | DeepSeek API 返回错误 | 500 |
| `InternalError` | 内部处理异常 | 500 |
| `Timeout` | 任务执行超时 | 500 |

### 错误响应格式

```json
{
  "task_id": "tsk_01K826359K0WJW3RBETNYVP16Z",
  "status": "failed",
  "error": {
    "error_code": "APIError",
    "error_message": "DeepSeek API error: Rate limit exceeded",
    "metadata": {
      "error_type": "deepseek_api",
      "api_error_type": "rate_limit_exceeded",
      "api_error_code": "rate_limit"
    }
  }
}
```

### 重试策略

- **重试次数**: 3次（可配置）
- **退避策略**: 指数退避（1s, 2s, 4s）
- **重试条件**: 连接错误、超时错误、429状态码
- **不重试**: API 错误、认证错误、参数错误
- **流式重试**: 流式请求开始后不自动重试

### 流式处理

#### Server-Sent Events 格式
```
data: {"choices": [{"delta": {"content": "Hello"}}]}
data: {"choices": [{"delta": {"content": " world"}}]}
data: [DONE]
```

#### 流式响应特性
- **增量输出**: 实时返回生成的内容片段
- **完成检测**: `[DONE]` 信号标识响应完成
- **错误恢复**: 网络错误自动重连
- **资源管理**: 支持主动取消和清理

## 性能优化

### 连接池配置

```python
limits=httpx.Limits(
    max_keepalive_connections=5,  # 保持活动连接数
    max_connections=10            # 最大连接数
)
```

### 超时控制

- **连接超时**: 30秒（可配置）
- **读取超时**: 30秒（可配置）
- **任务超时**: 30秒（可配置）

### 缓存策略

- HTTP 连接复用
- 客户端实例单例模式
- 响应结果 TTL 缓存（10分钟）

## 监控与日志

### 结构化日志

```json
{
  "timestamp": "2024-01-20T10:30:00Z",
  "level": "info",
  "logger": "src.app.services.deepseek_client",
  "message": "Chat completion successful",
  "usage": {
    "prompt_tokens": 10,
    "completion_tokens": 5,
    "total_tokens": 15
  },
  "function": "zh2en",
  "worker": "worker-0",
  "task_id": "tsk_01K826359K0WJW3RBETNYVP16Z"
}
```

### 关键指标

- **API 使用量**: Token 消耗统计
- **响应时间**: P50, P95, P99 延迟
- **错误率**: 按错误类型分类
- **成功率**: 整体和分功能成功率
- **队列性能**: 任务处理速度

## 项目结构

```
src/app/services/
├── deepseek_client.py          # HTTP 客户端实现
├── deepseek_executor.py        # 业务逻辑层
└── worker.py                   # 集成点（已修改）

tests/services/
├── test_deepseek_client.py           # 客户端测试
├── test_deepseek_client_simple.py    # 简化客户端测试
├── test_deepseek_executor.py         # 执行器测试
├── test_deepseek_integration.py      # 集成测试
└── test_deepseek_stream.py           # 流式处理测试

src/app/utils/
└── sse.py                            # SSE 解析器

docs/
├── DeepSeek_Integration_Guide.md     # 详细集成指南
└── deepseek.md                       # 本文档

examples/
└── deepseek_example.py               # 使用示例
```

## 开发和测试

### 本地开发

```bash
# 1. 设置环境变量
cp .env.example.deepseek .env
# 编辑 .env 文件，设置 DEEPSEEK_API_KEY

# 2. 运行测试
python -m pytest tests/services/test_deepseek_*.py -v

# 3. 运行示例
python examples/deepseek_example.py
```

### 测试覆盖

- **单元测试**: 客户端和执行器逻辑测试
- **集成测试**: 端到端工作流测试
- **流式测试**: SSE 解析和流式响应测试
- **错误处理测试**: 各种异常场景测试
- **性能测试**: 并发和延迟测试

```bash
# 运行所有 DeepSeek 相关测试
python -m pytest tests/services/test_deepseek_* -v

# 运行流式处理测试
python -m pytest tests/services/test_deepseek_stream.py -v

# 运行特定测试
python -m pytest tests/services/test_deepseek_executor.py::TestPromptConstructor -v
```

## 故障排查

### 常见问题

#### 1. API 密钥问题
```bash
# 检查环境变量
echo $DEEPSEEK_API_KEY

# 验证 API 密钥
curl -H "Authorization: Bearer $DEEPSEEK_API_KEY" \
     https://api.deepseek.com/v1/models
```

#### 2. 连接问题
```bash
# 测试网络连接
curl -I https://api.deepseek.com/v1/models

# 检查防火墙设置
telnet api.deepseek.com 443
```

#### 3. 性能问题
```bash
# 启用调试日志
export LOG_LEVEL=DEBUG
python -m src.app.main

# 监控资源使用
htop
```

### 调试模式

```bash
# 启用详细日志
export LOG_LEVEL=DEBUG

# 运行服务
python -m src.app.main

# 查看日志
tail -f logs/app.log
```

## 扩展性

### 添加新功能

1. 在 `DeepSeekExecutor` 中添加新方法
2. 在 `PromptConstructor` 中添加提示词逻辑
3. 在函数元数据中注册新功能
4. 添加相应的测试用例

### 支持新模型

```python
# 配置新模型
export MODEL_NAME=deepseek-coder
export DEEPSEEK_API_BASE=https://api.deepseek.com/v1

# 或在代码中配置
client = DeepSeekClient(
    model="deepseek-coder",
    base_url="https://api.deepseek.com/v1"
)
```

### 批处理支持

```python
# 未来扩展点
async def execute_batch(
    self,
    requests: List[TaskRequest]
) -> List[TaskResult]:
    """批量执行任务"""
    pass
```

## 安全考虑

### API 密钥管理
- 使用环境变量存储密钥
- 定期轮换 API 密钥
- 使用最小权限原则
- 监控 API 使用情况

### 输入验证
- 文本长度限制（2000字符）
- 恶意内容过滤
- 参数类型验证
- JSON 格式验证

### 日志安全
- 不记录敏感输入数据
- 脱敏处理 PII 信息
- 安全的日志存储
- 定期日志清理

## 版本历史

### v1.0.0 (当前版本)
- ✅ DeepSeek API 客户端实现
- ✅ 翻译功能（zh2en, en2zh）
- ✅ 文本摘要功能（多格式支持）
- ✅ 错误处理和重试机制
- ✅ 完整测试覆盖
- ✅ 性能优化
- ✅ 监控和日志

### 未来版本计划
- ✅ 流式响应支持 (已完成)
- ✅ API 路由集成 (已完成)
- 🔄 更多语言对支持
- 🔄 批处理功能
- 🔄 缓存层实现
- 🔄 高级速率限制
- 🔄 WebSocket 支持
- 🔄 实时协作功能

## 相关文档

- [DeepSeek 官方文档](https://platform.deepseek.com/docs)
- [API 协议文档](protocol.md)
- [架构文档](architecture.md)
- [集成指南](DeepSeek_Integration_Guide.md)
- [实现摘要](DeepSeek_Implementation_Summary.md)