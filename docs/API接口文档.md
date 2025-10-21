# AI 后端接口规范 v1.1（功能分路由 + POST 流式订阅 + Summarize 随输入语言）

适用范围：单机小模块；无鉴权；CORS 放开；DeepSeek 为底层模型（对客户端透明）；支持异步任务（提交入队）与流式（边发边收）；不使用伪代码或 mock。

---

## 0. 总览

- 基础信息
  - Base URL: http://{HOST}:{PORT}/v1
  - 版本：v1（路径版本）
  - 内容类型：非流式为 application/json；流式响应为 text/event-stream
  - 字符编码：UTF-8
- 功能集合
  - zh2en：中文 → 英文翻译
  - en2zh：英文 → 中文翻译
  - summarize：文本总结（默认要点式；输出语言自动随输入语言）
- 任务模型
  - 状态：pending → running → succeeded | failed
  - 结果 TTL：10 分钟（过期后查询返回 404）
  - 执行超时：30s（running 开始计时）
- 并发与排队
  - 最大并发 worker：4（服务端配置）
  - 队列长度：有限（服务端配置），队列满时提交返回 429

提示（前端流式接入）
- 因流式采用 POST 返回 text/event-stream，浏览器不能用原生 EventSource；请用 fetch + ReadableStream 解析 SSE 帧。

---

## 1. 统一约定

### 1.1 头信息
- 通用请求头
  - Content-Type: application/json
  - Accept: application/json（非流式）或 text/event-stream（流式）
- 请求追踪
  - X-Request-Id：由服务端生成并在响应体回显（客户端无需提供）
- 非缓存
  - Cache-Control: no-store
- 流式响应头
  - Content-Type: text/event-stream
  - Cache-Control: no-cache
  - Connection: keep-alive
  - X-Accel-Buffering: no

### 1.2 统一错误模型
- 状态码：400/404/409/422/429/500/502/503/504
- 错误响应体
```json
{
  "code": "BadRequest",
  "message": "input must be non-empty and <= 2000 chars",
  "details": { "field": "input", "limit": 2000 },
  "requestId": "req_01J6Q9D7XNDW8A3M6R1C2V5BHY"
}
```
- 常见错误码说明
  - BadRequest（400）：业务逻辑错误（如任务 ID 格式错误、选项不支持等）
  - UnprocessableEntity（422）：请求参数验证错误（字段缺失/类型错误/长度超限/非法字符）
  - NotFound（404）：任务不存在或已过期
  - Conflict（409）：资源状态冲突（如任务 ID 已存在）
  - TooManyRequests（429）：队列已满
  - InternalError（500）：服务内部错误
  - UpstreamError（502/503/504）：DeepSeek 调用异常/超时

### 1.3 校验与限制
- 必填字段
  - 任务提交：input（和可选 options）
  - 流式订阅：taskId
- function 枚举（能力层）：zh2en | en2zh | summarize
- input
  - 类型 string，trim 后非空，UTF-8
  - 长度 ≤ 2000 字符（三种功能统一限制）
  - 禁止不可打印控制字符（如 \0）；允许换行（统一为 \n）
- summarize.options（可选）
  - format：bullets | paragraph | title_and_paragraph | json_struct（默认 bullets）
  - length：short | medium | long（默认 short）
  - 输出语言：自动随输入语言（不提供 target_language）
- 成功响应包装（非流式）
```json
{
  "code": "OK",
  "message": "success",
  "data": {},
  "requestId": "req_01J6Q9D7XNDW8A3M6R1C2V5BHY"
}
```

---

## 2. 接口定义

### 2.1 获取功能列表
- 方法与路径：GET /v1/functions
- 语义：返回当前服务支持的功能及限制
- 成功响应（200）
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
      },
      {
        "id": "en2zh",
        "name": "英文转中文",
        "description": "将英文文本翻译为中文",
        "limits": { "input_max_chars": 2000 },
        "streamable": true
      },
      {
        "id": "summarize",
        "name": "文本总结",
        "description": "对文本进行要点式或段落式总结；输出语言随输入语言自动匹配",
        "limits": { "input_max_chars": 2000 },
        "streamable": true,
        "options": {
          "format": ["bullets","paragraph","title_and_paragraph","json_struct"],
          "length": ["short","medium","long"]
        }
      }
    ]
  },
  "requestId": "req_01J6Q9D7XNDW8A3M6R1C2V5BHY"
}
```

### 2.2 提交任务（功能分路由，客户端自带任务 ID）
- 说明
  - {id} 为客户端生成的任务 ID（推荐 tsk_ + ULID），必须全局唯一；若重复返回 409。
  - 成功后进入 pending；队列满返回 429。
  - 三条路由的响应结构一致。

- 中译英
  - 方法与路径：POST /v1/tasks/zh2en/{id}
  - 请求体
```json
{ "input": "今天天气不错。" }
```
  - 成功（202）
```json
{
  "code": "Accepted",
  "message": "task accepted",
  "data": {
    "taskId": "tsk_01J6Q9C3WQ8V6P7K4JZ0N5AFYR",
    "status": "pending",
    "ttlSeconds": 600
  },
  "requestId": "req_01J6Q9D7XNDW8A3M6R1C2V5BHY"
}
```

- 英译中
  - 方法与路径：POST /v1/tasks/en2zh/{id}
  - 请求体
```json
{ "input": "The weather is nice today." }
```
  - 成功（202）：同上

- 文本总结
  - 方法与路径：POST /v1/tasks/summarize/{id}
  - 请求体
```json
{
  "input": "你的原文文本……",
  "options": { "format": "bullets", "length": "short" }
}
```
  - 成功（202）：同上

- 可能错误（共通）
  - 400 BadRequest：任务 ID 格式错误、选项不支持等业务逻辑错误
  - 422 UnprocessableEntity：字段缺失/非法、长度超限、编码异常等参数验证错误
  - 409 Conflict：任务 ID 已存在
  - 429 TooManyRequests：队列已满
  - 500 InternalError

### 2.3 流式订阅（POST，仅订阅模式）
- 方法与路径：POST /v1/stream
- 语义：通过 POST 建立 SSE 流式连接，按 taskId 订阅已提交任务的增量输出
- 请求体
```json
{ "taskId": "tsk_01J6Q9C3WQ8V6P7K4JZ0N5AFYR" }
```
- 成功响应
  - 状态码：200
  - 响应头：Content-Type: text/event-stream; Cache-Control: no-cache; Connection: keep-alive; X-Accel-Buffering: no
  - 事件类型
    - event: info（可选）— 状态提示，如 {"status":"waiting"} 或 {"status":"running"}
    - event: data — 增量文本片段，{"delta":"..."}；每片后立即 flush
    - event: done — 结束信号，{"usage":{...}} 或 {"status":"completed"} 用于已完成任务
    - event: error — 错误并终止
    - 心跳：每 15s 注释行 ": keep-alive"
- 可能错误
  - 422 UnprocessableEntity：taskId 缺失/非法（参数验证错误）
  - 404 NotFound：任务不存在或已过期
  - 500/502/503/504：内部或上游错误
- 重连语义
  - **已完成任务重连**：对于状态为 succeeded 或 failed 的任务，订阅仍返回 200，并立即推送缓存的结果或错误事件，最后发送 `event: done`。这允许客户端在连接断开后重连获取最终结果。

- SSE 帧示例

**实时流式任务示例**
```
event: info
data: {"status":"running"}

event: data
data: {"delta":"第一段增量文本"}

event: data
data: {"delta":"第二段增量文本"}

event: done
data: {"usage":{"input_tokens":120,"output_tokens":60}}
```

**已完成任务重连示例（成功任务）**
```
event: info
data: {"status":"completed","result":"这是完整的任务结果"}

event: done
data: {"status":"completed"}
```

**已完成任务重连示例（失败任务）**
```
event: error
data: {"code":"ExecutionError","message":"任务执行失败"}

event: done
data: {"status":"failed"}
```

---

## 3. 上游 DeepSeek 流式调用对齐（真实请求结构）

- 请求
  - 方法：POST
  - URL：https://api.deepseek.com/v1/chat/completions
  - 头：
    - Authorization: Bearer {DEEPSEEK_API_KEY}
    - Content-Type: application/json
  - Body（关键字段）
```json
{
  "model": "deepseek-chat",
  "stream": true,
  "temperature": 0.2,
  "messages": [
    { "role": "system", "content": "You are a helpful assistant." },
    { "role": "user", "content": "用户输入文本/或包含翻译/总结指令的提示词" }
  ]
}
```
- 响应（SSE 数据流，行前缀 data:）
```
data: {"id":"...","object":"chat.completion.chunk","choices":[{"delta":{"content":"片段1"}}]}
data: {"id":"...","object":"chat.completion.chunk","choices":[{"delta":{"content":"片段2"}}]}
data: [DONE]
```
- 服务端适配要点
  - 逐行解析 data: …：
    - 若为 JSON 且 choices[0].delta.content 存在，转发为 event:data，data={"delta":"..."}，并 flush
    - 若为 data: [DONE]，发送 event:done 并结束
  - 出错处理：未开始输出时返回错误状态码或在流中发送 event:error；已开始则发送 event:error 后结束
  - 客户端断开：立即取消下游请求，释放资源

- 提示词策略（示例思想）
  - zh2en/en2zh：system 明确“忠实翻译，不添加新信息；目标语言为英文/中文”
  - summarize：system 明确“仅基于原文，不编造；输出语言与输入语言一致；默认要点式，条数由 length 决定”

---

## 4. 语义与状态机（本版定稿）

- 路由与职责
  - GET /v1/functions：能力自描述
  - POST /v1/tasks/zh2en/{id}：提交中译英任务，入队
  - POST /v1/tasks/en2zh/{id}：提交英译中任务，入队
  - POST /v1/tasks/summarize/{id}：提交总结任务，入队
  - POST /v1/stream：订阅模式，根据 taskId 进行流式（适配已入队任务）

- 状态机
  - pending：已入队，等待执行
  - running：执行中（与 DeepSeek 建立请求并接收增量）
  - succeeded：执行完成，结果可用（保留 10 分钟）
  - failed：执行失败，包含 error（Timeout | UpstreamError | Cancelled | ValidationError 等）

- 时序与约束
  1) 客户端 POST /v1/tasks/{function}/{id} → 任务进入 pending（202）
  2) worker 取出 → running
  3a) 正常完成 → succeeded（TTL=600s）
  3b) 异常 → failed（含错误类型与信息）
  3c) 流式过程中客户端断开 → 取消上游请求，任务记为 failed: Cancelled（或依策略处理）
  - 执行超时：running 起计 30s；超时 → failed: Timeout
  - 并发限制：最多 4 个任务同时 running
  - 队列长度：超限即拒绝 429
  - 幂等性：{id} 必须唯一，重复提交返回 409

---

## 5. 客户端使用建议

- 任务提交
  - 为每次任务生成 tsk_ + ULID 作为 {id}，避免冲突与枚举风险
- 流式订阅（浏览器）
  - fetch POST /v1/stream，读取 Response.body（ReadableStream），逐帧解析
  - 追加 data.delta 到 UI；收到 done 收尾；收到 error 终止显示
  - 定期心跳": keep-alive"可忽略
- 重连与容错
  - **已完成任务重连**：如果连接断开，可以重新订阅同一 taskId。对于已完成的任务，会立即返回缓存结果并发送 done 事件。
  - 429 建议指数退避（500–1000ms 起，最大 5–10s）
  - 上游 5xx/网络瞬断：服务端内部有限重试（对流式已开始的请求不重试）

---

## 6. 非功能与运维

- CORS：允许 Origin/Methods/Headers；不使用 Cookie/鉴权
- 日志：结构化（时间、level、requestId、path、status、耗时）；错误含堆栈，避免记录用户全文
- Flush：每条 data、心跳、done/error 后立即 flush
- 超时与取消：执行超时 30s；客户端断开立即取消下游请求
- 配置：.env 统一管理 HOST/PORT、DEEPSEEK_API_KEY、DEEPSEEK_API_BASE、MODEL_NAME、TIMEOUT_MS、WORKERS、QUEUE_MAX 等
