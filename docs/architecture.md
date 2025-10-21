# 架构文档 - 任务队列与并发执行框架

## 概述

本文档描述了 ECT LLM API v1 的任务队列与并发执行框架架构，实现了完整的任务生命周期管理。

## 系统架构

### 核心组件

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   TaskManager    │    │   TaskWorker     │    │  ExpirySweeper  │
│                 │    │                 │    │                 │
│ • 任务队列       │◄──►│ • Worker 池      │◄──►│ • TTL 清理        │
│ • 状态存储       │    │ • 并发控制       │    │ • 自动过期       │
│ • 队列统计       │    │ • 超时处理       │    │ • 后台任务       │
└─────────────────┘    └─────────────────┘    └─────────────────┘
         │                       │                       │
         ▼                       ▼                       ▼
┌─────────────────────────────────────────────────────────────────┐
│                     FastAPI Application                        │
│                                                                 │
│ • 请求处理 → TaskManager.submit_task()                       │
│ • Worker 池启动/停止 (lifespan)                               │
│ • TTL 清理服务启动/停止                                         │
└─────────────────────────────────────────────────────────────────┘
```

### 数据模型

#### TaskStatus 枚举
- **PENDING**: 任务已提交，等待执行
- **RUNNING**: 任务正在执行中
- **SUCCEEDED**: 任务执行成功
- **FAILED**: 任务执行失败

#### TaskRecord 数据结构
```python
TaskRecord {
    task_id: str           # 唯一任务标识 (tsk_ + ULID)
    function: str          # 执行函数 (zh2en, en2zh, summarize)
    input: str             # 输入文本
    options: dict          # 函数选项 (summarize 专用)
    status: TaskStatus     # 当前状态
    result: str | None     # 执行结果 (成功时)
    error: TaskError | None # 错误信息 (失败时)
    created_at: datetime   # 创建时间
    updated_at: datetime   # 更新时间
    started_at: datetime | None  # 开始时间
    completed_at: datetime | None # 完成时间
    expires_at: datetime | None # 过期时间
}
```

## 核心功能

### 1. 任务提交流程

```mermaid
sequenceDiagram
    participant C as Client
    participant A as API
    participant M as TaskManager
    participant Q as Queue

    C->>A: POST /v1/tasks/{function}/{task_id}
    A->>M: submit_task(task_id, function, input)
    M->>M: 检查重复 ID
    M->>M: 检查队列容量
    M->>M: 创建 TaskRecord
    M->>Q: put(task_id)
    M->>A: 返回 202 Accepted
    A->>C: 返回任务接受响应
```

### 2. Worker 执行流程

```mermaid
sequenceDiagram
    participant W as Worker
    participant Q as Queue
    participant M as TaskManager
    participant E as Executor

    loop Worker 循环
        W->>Q: get()
        Q-->>W: task_id
        W->>M: transition_task(task_id, RUNNING)
        W->>E: execute(function, input, options)
        Note over W: 使用 asyncio.wait_for(timeout)
        alt 执行成功
            E-->>W: result
            W->>M: set_result(result)
        else 执行超时
            W->>M: set_error("Timeout", ...)
        else 执行异常
            W->>M: set_error("InternalError", ...)
        end
        W->>Q: task_done()
    end
```

### 3. TTL 清理机制

```mermaid
sequenceDiagram
    participant S as ExpirySweeper
    participant M as TaskManager
    participant T as TaskRecord

    loop 每 60 秒
        S->>M: cleanup_expired_tasks()
        M->>M: 遍历所有任务记录
        alt 任务已过期
            M->>T: is_expired() == True
            M->>M: 删除过期任务
            M->>M: 统计+1
        end
        S-->>S: 记录清理数量
    end
```

## 并发控制

### Worker 池配置
- **默认 Worker 数量**: 1 (通过 `WORKERS` 配置)
- **并发限制**: 同时运行的最多任务数 = Worker 数量
- **队列容量**: 100 (通过 `QUEUE_MAX` 配置)

### 超时控制
- **执行超时**: 30 秒 (通过 `TIMEOUT_MS` 配置)
- **结果 TTL**: 600 秒 (10 分钟)
- **错误 TTL**: 600 秒

## 错误处理

### 错误类型
- **Timeout**: 执行超时
- **InternalError**: 内部执行异常
- **Conflict**: 任务 ID 重复
- **TooManyRequests**: 队列已满
- **NotFound**: 任务不存在或已过期

### 错误响应格式
```json
{
  "code": "Timeout",
  "message": "Task execution timed out after 30s",
  "details": {"timeout_seconds": 30},
  "requestId": "req_01K826359K0WJW3RBETNYVP16Z"
}
```

## 监控与统计

### 队列统计
```json
{
  "queue_size": 5,
  "max_queue_size": 100,
  "task_counts": {
    "pending": 2,
    "running": 1,
    "succeeded": 50,
    "failed": 3
  },
  "total_tasks": 56,
  "stats": {
    "total_submitted": 58,
    "total_completed": 50,
    "total_failed": 3,
    "total_expired": 2
  }
}
```

### Worker 统计
```json
{
  "max_workers": 1,
  "active_workers": 1,
  "running_tasks": 1,
  "shutdown_requested": false
}
```

## 测试覆盖

### 单元测试 (74 个测试用例)
- **队列基础测试** (9 个): 入队、容量限制、重复 ID、状态转换
- **Worker 生命周期测试** (7 个): 启动/停止、任务执行、并发限制、超时处理
- **TTL 清理测试** (6 个): 手动清理、自动清理、统计、回调

### 集成测试
- 应用生命周期管理
- 服务间协调
- 错误传播

## 验证清单 ✅

- ✅ 提交超过 `QUEUE_MAX` 的任务返回 429
- ✅ 重复 `task_id` 提交返回 409
- ✅ Worker 同时运行任务数不超过 `WORKERS`
- ✅ 超时任务状态为 `failed: Timeout`
- ✅ 成功/失败任务在 10 分钟后自动清理
- ✅ 74 个单元测试全部通过

## 性能特征

### 吞吐量
- **理论最大吞吐量**: Worker 数量 × (1 / 平均执行时间)
- **队列缓冲**: 100 个任务缓冲
- **并发执行**: 根据配置的 Worker 数量

### 延迟
- **任务提交延迟**: < 1ms (内存操作)
- **队列等待延迟**: 取决于队列长度和 Worker 数量
- **执行延迟**: 取决于具体函数和输入大小

### 资源使用
- **内存**: 每个任务记录约 1KB
- **CPU**: Worker 池并发执行
- **网络**: 仅用于 DeepSeek API 调用 (后续阶段)

## 扩展性

### 水平扩展
- 增加 Worker 数量提升并发处理能力
- 增加队列容量提升缓冲能力

### 功能扩展
- 支持自定义执行器 (用于测试)
- 支持优先级队列 (未来扩展)
- 支持任务依赖关系 (未来扩展)

## DeepSeek API 集成架构

### 集成组件

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   TaskWorker    │───▶│ DeepSeekExecutor│───▶│ DeepSeekClient  │
│                 │    │                 │    │                 │
│ • 任务调度       │    │ • 业务逻辑       │    │ • HTTP 客户端    │
│ • 超时控制       │    │ • 提示词构造     │    │ • 重试逻辑       │
│ • 错误处理       │    │ • 响应格式化     │    │ • 连接池管理     │
└─────────────────┘    └─────────────────┘    └─────────────────┘
                                                       │
                                                       ▼
                                              ┌─────────────────┐
                                              │ DeepSeek API    │
                                              │                 │
                                              │ • 翻译服务       │
                                              │ • 文本摘要       │
                                              └─────────────────┘
```

### 处理流程

1. **任务接收**: TaskWorker 从队列获取任务
2. **业务处理**: DeepSeekExecutor 构造提示词并调用 API
3. **网络请求**: DeepSeekClient 处理 HTTP 请求和重试
4. **结果处理**: 格式化响应并更新任务状态

### 错误处理策略

- **网络错误**: 指数退避重试 (3次，可配置)
- **API 错误**: 直接返回错误信息
- **超时错误**: 设置合理的超时时间
- **JSON 错误**: 结构化错误响应
- **流式错误**: SSE 解析错误处理
- **取消支持**: 请求取消和资源清理

## 下一步

### Step 5: API 路由实现 (已完成)
- ✅ SSE 流式响应处理 (已完成)
- ✅ SSE 解析器实现 (已完成)
- ✅ `/v1/tasks/{function}/{id}` 任务提交端点实现
- ✅ `/v1/stream` 流式订阅端点实现
- ✅ 路由结构搭建和版本管理
- ✅ 依赖注入和错误处理集成
- ✅ 完整的路由测试覆盖

### Step 6: 性能优化和监控增强
- 添加 Prometheus 指标收集
- 实现 Grafana 仪表盘
- 优化连接池和缓存策略

### Step 7: 部署配置和运维支持
- Docker 容器化部署
- Kubernetes 配置
- 生产环境监控和告警

本架构为 DeepSeek API 集成提供了坚实的基础，支持高并发、可靠的任务执行和完善的错误处理机制。通过模块化设计，系统具有良好的可扩展性和可维护性。