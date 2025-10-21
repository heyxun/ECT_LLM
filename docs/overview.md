# 项目概览

## 项目结构

```
ECT_LLM/
├── src/app/                   # 应用核心代码
│   ├── __init__.py            # 包初始化
│   ├── main.py                # FastAPI 应用入口
│   ├── config.py               # 配置模块
│   ├── middleware.py          # 中间件（请求ID、日志）
│   └── routes/                # 路由模块
│       └── __init__.py
├── configs/                    # 配置文件
│   └── settings.py            # 应用设置
├── tests/                     # 测试代码
│   ├── __init__.py
│   └── test_smoke.py          # 冒烟测试
├── scripts/                   # 脚本文件
│   └── dev.sh                 # 开发服务器启动脚本
├── docs/                      # 文档
│   ├── architecture.md        # 架构文档
│   ├── protocol.md            # 协议与数据模型文档
│   └── overview.md            # 项目概览
├── .github/workflows/          # CI 工作流
│   └── ci.yml                 # GitHub Actions 配置
├── .env.example               # 环境变量模板
├── .venv/                     # 虚拟环境
├── requirements.txt           # 依赖清单
├── pyproject.toml             # 项目配置（ruff、black、pytest）
├── Makefile                    # 开发命令
└── README.md                  # 项目说明
```

## 技术栈

- **Web 框架**: FastAPI
- **ASGI 服务器**: Uvicorn
- **配置管理**: Pydantic Settings + python-dotenv
- **日志**: Structlog
- **代码质量**: Ruff (linting + formatting), Black (formatting)
- **测试**: Pytest + pytest-asyncio
- **请求追踪**: ULID-based Request ID
- **CI/CD**: GitHub Actions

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

### CI/CD
- 推送到 `main` 或 `dev` 分支自动触发 CI
- 支持多个 Python 版本测试 (3.11, 3.12, 3.13)
- 自动运行 linting、格式化检查和测试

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
- `LOG_LEVEL`: 日志级别 (默认: INFO)

## 后续开发阶段

### 第二阶段：任务管理服务
- 任务队列实现
- 任务状态管理
- 并发控制

### 第三阶段：DeepSeek API 集成
- API 客户端封装
- 错误处理和重试机制
- 请求/响应模型定义

### 第四阶段：用户 API 路由
- 路由实现
- 请求验证
- 响应格式化

### 第五阶段：测试和优化
- 完整测试覆盖
- 性能优化
- 部署配置

## 设计原则

1. **类型安全**: 使用 Pydantic 进行数据验证和类型检查
2. **可观测性**: 结构化日志和请求追踪
3. **可配置性**: 灵活的配置管理
4. **代码质量**: 自动化 linting、格式化和测试
5. **可扩展性**: 模块化设计便于后续功能扩展