# 协议与数据模型文档

## 概述

本文档描述了 ECT LLM API v1 的协议规范和数据模型实现，包括请求/响应格式、错误处理、ID 规范等。

## 基础信息

- **Base URL**: `http://{HOST}:{PORT}/v1`
- **Content-Type**: `application/json`
- **字符编码**: UTF-8
- **功能支持**: zh2en (中译英)、en2zh (英译中)、summarize (文本总结)

## 请求 ID 规范

### 格式
- **请求 ID**: `req_` + 26位 ULID (例: `req_01K826359K0WJW3RBETNYVP16Z`)
- **任务 ID**: `tsk_` + 26位 ULID (例: `tsk_01K826359K0WJW3RBETNYVP16Z`)

### ULID 特性
- 26位 Base32 编码 (Crockford's base32)
- 时间排序性
- 高概率全局唯一
- URL 安全

## 统一响应格式

### 成功响应
```json
{
  "code": "OK",
  "message": "success",
  "data": {},
  "requestId": "req_01K826359K0WJW3RBETNYVP16Z"
}
```

### 错误响应
```json
{
  "code": "BadRequest",
  "message": "input must be non-empty and <= 2000 chars",
  "details": { "field": "input", "limit": 2000 },
  "requestId": "req_01K826359K0WJW3RBETNYVP16Z"
}
```

## 数据模型

### 请求模型

#### TaskSubmitRequest
```json
{
  "input": "string",           // 必填，trim 后非空，≤ 2000 字符
  "options": {                 // 可选，仅 summarize 使用
    "format": "bullets|paragraph|title_and_paragraph|json_struct",
    "length": "short|medium|long"
  }
}
```

#### StreamSubscribeRequest
```json
{
  "taskId": "tsk_01K826359K0WJW3RBETNYVP16Z"  // 必填，tsk_ 前缀 + ULID
}
```

### 响应模型

#### FunctionsResponse
```json
{
  "functions": [
    {
      "id": "zh2en",
      "name": "中文转英文",
      "description": "将中文文本翻译为英文",
      "limits": { "input_max_chars": 2000 },
      "streamable": true,
      "options": null
    },
    {
      "id": "summarize",
      "name": "文本总结",
      "description": "对文本进行要点式或段落式总结；输出语言随输入语言自动匹配",
      "limits": { "input_max_chars": 2000 },
      "streamable": true,
      "options": {
        "format": ["bullets", "paragraph", "title_and_paragraph", "json_struct"],
        "length": ["short", "medium", "long"]
      }
    }
  ]
}
```

## 错误码

### 客户端错误 (4xx)
- **BadRequest** (400): 参数缺失/类型错误/长度超限/非法字符
- **NotFound** (404): 任务不存在或已过期
- **Conflict** (409): 资源状态冲突 (任务 ID 重复、已完成任务请求流式)
- **TooManyRequests** (429): 队列已满

### 服务端错误 (5xx)
- **InternalError** (500): 服务内部错误
- **UpstreamError** (502/503/504): DeepSeek 调用异常/超时

## API 端点

### GET /v1/functions
获取支持的功能列表。

**响应示例**:
```json
{
  "code": "OK",
  "message": "success",
  "data": {
    "functions": [
      {
        "id": "zh2en",
        "name": "中文转英文",
        "description": "将中文文本翻译为英文",
        "limits": { "input_max_chars": 2000 },
        "streamable": true
      }
    ]
  },
  "requestId": "req_01K826359K0WJW3RBETNYVP16Z"
}
```

## 输入验证规则

### input 字段
- **类型**: string
- **处理**: 自动 trim 前后空格
- **长度**: trim 后 ≤ 2000 字符
- **控制字符**: 自动移除 (保留换行符)
- **非空检查**: trim 后不能为空

### taskId 字段
- **前缀**: 必须以 "tsk_" 开头
- **ULID 部分**: 26位有效 Base32 字符
- **示例**: `tsk_01K826359K0WJW3RBETNYVP16Z`

### options 字段 (summarize 专用)
- **format**: bullets (默认) | paragraph | title_and_paragraph | json_struct
- **length**: short (默认) | medium | long

## 实现说明

### 技术栈
- **Web 框架**: FastAPI
- **数据验证**: Pydantic v2
- **ID 生成**: ulid2 (Crockford's base32)
- **日志**: Structlog

### 项目结构
```
src/app/
├── schemas/           # 数据模型定义
│   ├── requests.py   # 请求模型
│   ├── responses.py  # 响应模型
│   ├── errors.py     # 错误模型
│   └── functions.py  # 功能元数据
├── utils/
│   └── ids.py        # ID 校验和生成工具
├── routes/
│   └── functions.py  # API 路由
└── middleware.py     # 请求 ID 中间件
```

### 测试覆盖
- **Schema 验证**: 请求/响应模型测试
- **ID 校验**: ULID 生成和验证测试
- **功能测试**: API 端点集成测试
- **总计**: 52 个测试用例全部通过

## 示例用法

### 获取功能列表
```bash
curl -X GET "http://localhost:8000/v1/functions" \
  -H "Accept: application/json"
```

### 提交任务 (计划中)
```bash
curl -X POST "http://localhost:8000/v1/tasks/zh2en/tsk_$(ulid)" \
  -H "Content-Type: application/json" \
  -d '{"input": "今天天气不错"}'
```

### 订阅流式结果 (计划中)
```bash
curl -X POST "http://localhost:8000/v1/stream" \
  -H "Content-Type: application/json" \
  -H "Accept: text/event-stream" \
  -d '{"taskId": "tsk_01K826359K0WJW3RBETNYVP16Z"}'
```

## 开发状态

### ✅ 已完成
- [x] 数据模型定义和验证
- [x] 统一响应格式
- [x] ID 校验和生成 (tsk_/req_ 前缀)
- [x] 错误类型定义
- [x] GET /v1/functions 端点
- [x] 中间件请求 ID 管理
- [x] 全面的单元测试覆盖
- [x] DeepSeek API 集成 (zh2en, en2zh, summarize)
- [x] 任务队列和状态管理
- [x] 异步任务处理框架
- [x] Server-Sent Events (SSE) 流式处理支持
- [x] SSE 解析器和流式响应处理
- [x] 智能重试机制和错误恢复
- [x] 连接池优化和性能调优

### ✅ 已完成 (Step 5)
- [x] 任务提交端点 (/v1/tasks/{function}/{id}) - 支持 zh2en, en2zh, summarize
- [x] 流式订阅端点 (/v1/stream) - SSE 支持
- [x] 实时状态更新
- [x] 客户端断开处理
- [x] 统一错误处理和响应格式

### 🚧 后续开发 (Step 6+)
- [ ] WebSocket 支持
- [ ] 性能监控和指标收集
- [ ] 高级错误恢复机制

## 更新日志

### v1.3.0 (当前)
- 实现完整的 API 路由系统
- 支持异步任务提交 (/v1/tasks/{function}/{id})
- 实现流式结果订阅 (/v1/stream)
- 完整的依赖注入和错误处理
- 统一响应格式和状态码处理
- 全面的路由测试覆盖
- 支持所有三种功能：zh2en, en2zh, summarize

### v1.2.0
- 实现基础协议和数据模型
- 支持功能列表查询
- 完整的请求验证和错误处理
- ULID-based ID 系统
- DeepSeek API 集成 (翻译和摘要功能)
- 任务队列和异步处理框架
- 全面的错误处理和重试机制
- Server-Sent Events (SSE) 流式处理支持
- SSE 解析器和流式响应处理
- 智能重试机制和错误恢复
- 连接池优化和性能调优
- 200+ 个测试用例覆盖

### v1.0.0
- 实现基础协议和数据模型
- 支持功能列表查询
- 完整的请求验证和错误处理
- ULID-based ID 系统
- 52 个测试用例覆盖