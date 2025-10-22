# 项目概览

## 项目结构

```
ECT_LLM/
├── src/                       # 源代码根目录
│   ├── __init__.py           # 包初始化
│   └── app/                  # 应用核心代码
│       ├── __init__.py       # 应用包初始化
│       ├── main.py           # FastAPI 应用入口
│       ├── config.py         # 配置模块
│       ├── middleware.py     # 中间件（请求ID、日志）
│       ├── models/           # 数据模型
│       │   ├── __init__.py   # 模型包初始化
│       │   └── task.py       # 任务数据模型
│       ├── routes/           # 路由模块
│       │   ├── __init__.py   # 路由包初始化
│       │   ├── functions.py  # 功能路由
│       │   ├── tasks.py      # 任务路由
│       │   └── stream.py     # 流式API路由
│       ├── schemas/          # 请求/响应模式
│       │   ├── __init__.py   # 模式包初始化
│       │   ├── errors.py     # 错误模式
│       │   ├── functions.py  # 功能元数据
│       │   ├── requests.py   # 请求模式
│       │   └── responses.py  # 响应模式
│       ├── services/         # 服务层
│       │   ├── __init__.py   # 服务包初始化
│       │   ├── cleanup.py    # 任务清理服务
│       │   ├── deepseek_client.py # DeepSeek HTTP客户端
│       │   ├── deepseek_executor.py # DeepSeek业务逻辑
│       │   ├── queue.py      # 任务队列管理
│       │   ├── streaming.py  # 流式处理服务
│       │   └── worker.py     # 任务工作者
│       └── utils/            # 工具模块
│           ├── __init__.py   # 工具包初始化
│           ├── ids.py        # ID生成工具
│           ├── sse.py        # SSE解析器
│           └── sse_writer.py # SSE写入器
├── configs/                    # 配置文件
│   └── settings.py            # 应用设置
├── tests/                     # 测试代码
├── scripts/                   # 脚本文件
│   └── dev.sh                 # 开发服务器启动脚本
├── docs/                      # 文档
│   ├── 开发大计划.md           # 开发计划文档
│   ├── API接口文档.md          # API接口文档
│   ├── architecture.md        # 架构文档
│   ├── deepseek.md            # DeepSeek API 集成文档
│   ├── protocol.md            # 协议与数据模型文档
│   ├── streaming.md           # 流式处理文档
│   ├── api_examples.md        # API使用示例
│   └── overview.md            # 项目概览
├── .env.example               # 环境变量模板
├── conftest.py                # 项目级pytest配置
├── demo_stream.py             # 流式处理演示脚本
├── demo_stream_api.py         # 流式API演示脚本
├── requirements.txt           # 依赖清单
├── pyproject.toml             # 项目配置（ruff、black、pytest）
├── uv.lock                    # UV依赖锁定文件
├── Makefile                   # 开发命令
└── README.md                  # 项目说明
```

## 技术栈

- **Web 框架**: FastAPI
- **ASGI 服务器**: Uvicorn
- **AI 集成**: DeepSeek API (翻译、摘要)
- **HTTP 客户端**: httpx (异步、连接池)
- **配置管理**: Pydantic Settings + python-dotenv
- **日志**: Structlog (结构化JSON日志)
- **代码质量**: Ruff (linting + formatting), Black (formatting)
- **测试**: Pytest + pytest-asyncio
- **请求追踪**: ULID-based Request ID
- **重试机制**: Tenacity (指数退避)

## 核心功能

### 1. 健康检查
- 端点: `/health`
- 返回服务状态信息

### 2. 请求追踪
- 自动生成或使用传入的 `X-Request-Id` 头
- 基于 ULID 确保唯一性和排序性
- 响应中包含请求 ID 用于调试

### 3. 结构化日志
- JSON 格式输出
- 包含请求 ID、时间戳、日志级别等
- 便于日志聚合和分析

### 4. 配置管理
- 支持环境变量和 `.env` 文件
- 类型安全的配置验证
- 缓存机制提高性能

### 5. DeepSeek AI 功能
- **翻译服务**: 中文↔英文双向翻译
- **文本摘要**: 智能文本摘要，支持多种输出格式
- **语言检测**: 自动识别输入语言
- **异步处理**: 高并发异步任务处理
- **流式处理**: Server-Sent Events (SSE) 实时响应
- **流式API**: 专用流式处理端点和API
- **错误恢复**: 智能重试和错误处理
- **SSE解析**: 专门的流式数据解析器和写入器

### 6. 任务队列系统
- 异步任务队列
- 并发工作者池
- 任务状态管理
- TTL 自动清理
- 超时控制

### 7. 流式处理系统
- 实时流式响应
- SSE事件流处理
- 流式数据写入器
- 流式集成测试
- 演示脚本和示例

## 开发工作流

### 本地开发
```bash
# 安装依赖
make install

# 启动开发服务器
make dev
# 或
./scripts/dev.sh
```

### 代码质量
```bash
# 代码检查
make lint

# 代码格式化
make fmt

# 运行测试
make test
```

### DeepSeek 和流式处理测试
```bash
# 运行 DeepSeek 相关测试
python -m pytest tests/services/test_deepseek_* -v

# 运行流式处理测试
python -m pytest tests/services/test_deepseek_stream* -v
python -m pytest tests/routes/test_stream* -v
python -m pytest tests/streaming/ -v

# 运行示例测试
python -m pytest tests/test_deepseek_examples.py -v -s

# 运行集成测试
python -m pytest tests/test_api_integration.py -v

# 运行演示脚本
python demo_stream.py
python demo_stream_api.py
```

## 环境配置

### 必需的环境变量
- `DEEPSEEK_API_KEY`: DeepSeek API 密钥

### 可选的环境变量
- `HOST`: 服务器主机地址 (默认: 0.0.0.0)
- `PORT`: 服务器端口 (默认: 8000)
- `WORKERS`: 工作进程数 (默认: 1)
- `QUEUE_MAX`: 队列最大长度 (默认: 100)
- `DEEPSEEK_API_BASE`: DeepSeek API 基础 URL (默认: https://api.deepseek.com/v1)
- `MODEL_NAME`: 模型名称 (默认: deepseek-chat)
- `TIMEOUT_MS`: 超时时间毫秒 (默认: 30000)
- `MAX_RETRIES`: 最大重试次数 (默认: 3)
- `RETRY_BACKOFF_FACTOR`: 重试退避因子 (默认: 1.0)
- `LOG_LEVEL`: 日志级别 (默认: INFO)

## 开发状态

### ✅ 已完成阶段
- **第一阶段**: 项目基础与环境准备
- **第二阶段**: 协议与数据模型落地
- **第三阶段**: 任务队列与并发执行框架
- **第四阶段**: DeepSeek API 集成 (含流式处理)
- **第五阶段**: API 路由实现 (含任务提交和流式订阅)
- **第六阶段**: 流式处理系统完善 (SSE写入器、专用流式API)

## 设计原则

1. **类型安全**: 使用 Pydantic 进行数据验证和类型检查
2. **可观测性**: 结构化日志和请求追踪
3. **可配置性**: 灵活的配置管理
4. **代码质量**: 自动化 linting、格式化和测试
5. **可扩展性**: 模块化设计便于后续功能扩展