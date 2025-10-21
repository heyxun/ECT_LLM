# 流式输出文档

## 概述

本项目实现了基于 Server-Sent Events (SSE) 的流式输出功能，允许客户端实时接收任务执行进度和结果。

## 接口说明

### POST /v1/stream

订阅任务的流式输出结果。

#### 请求格式

```json
{
  "taskId": "tsk_1234567890ABCDEFGHJKMNPQRST"
}
```

**参数说明：**
- `taskId`: 任务ID，必须以 `tsk_` 开头，后跟26位ULID字符

#### 响应格式

响应为 `text/event-stream` 格式，包含以下事件类型：

##### 1. info 事件
状态更新事件。

```
event: info
data: {"status": "waiting", "message": "Task queued, waiting to start"}

event: info
data: {"status": "running", "message": "Task started processing"}

event: info
data: {"status": "completed", "result": "处理结果"}
```

**状态类型：**
- `waiting`: 任务正在排队等待
- `running`: 任务正在执行
- `completed`: 任务已完成（仅用于已完成的任务回放）

##### 2. data 事件
数据内容事件，包含函数执行的增量输出。

```
event: data
data: {"content": "Hello"}

event: data
data: {"content": " world"}

event: data
data: {"content": "!"}
```

##### 3. done 事件
完成信号事件。

```
event: done
data: {"status": "completed"}

event: done
data: {"status": "completed", "usage": {"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30}}
```

##### 4. error 事件
错误事件。

```
event: error
data: {"code": "NotFound", "message": "Task not found or expired"}

event: error
data: {"code": "ExecutionError", "message": "Function execution failed", "details": "..."}
```

##### 5. 心跳事件
为保持连接活跃，每15秒发送一次心跳：

```
: keep-alive
```

#### 响应头

```
Content-Type: text/event-stream
Cache-Control: no-cache
Connection: keep-alive
X-Accel-Buffering: no
X-Request-Id: req_123456789
Access-Control-Allow-Origin: *
Access-Control-Allow-Headers: Cache-Control
```

## 客户端集成示例

### JavaScript (浏览器)

```javascript
async function subscribeToTaskStream(taskId) {
  try {
    const response = await fetch('/v1/stream', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ taskId })
    });

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { done, value } = await reader.read();

      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop() || '';

      for (const line of lines) {
        if (line.startsWith('event:')) {
          const eventType = line.substring(6).trim();
          console.log('Event type:', eventType);
        } else if (line.startsWith('data:')) {
          const data = JSON.parse(line.substring(5).trim());
          console.log('Event data:', data);

          // Handle different event types
          handleEvent(eventType, data);
        } else if (line.startsWith(':')) {
          // Heartbeat - ignore
          console.log('Heartbeat received');
        }
      }
    }
  } catch (error) {
    console.error('Stream error:', error);
  }
}

function handleEvent(eventType, data) {
  switch (eventType) {
    case 'info':
      console.log('Status:', data.status, data.message);
      if (data.status === 'completed' && data.result) {
        console.log('Final result:', data.result);
      }
      break;

    case 'data':
      console.log('Content chunk:', data.content);
      // Append to UI or build result
      break;

    case 'done':
      console.log('Stream completed');
      if (data.usage) {
        console.log('Token usage:', data.usage);
      }
      break;

    case 'error':
      console.error('Error:', data.code, data.message);
      if (data.details) {
        console.error('Details:', data.details);
      }
      break;
  }
}

// Usage
subscribeToTaskStream('tsk_1234567890ABCDEFGHJKMNPQRST');
```

### Python (requests + SSEClient)

```python
import requests
import json
import sseclient

def subscribe_to_task_stream(task_id):
    """Subscribe to task stream using Python."""

    url = "http://localhost:8000/v1/stream"
    payload = {"taskId": task_id}

    try:
        response = requests.post(
            url,
            json=payload,
            stream=True,
            headers={'Accept': 'text/event-stream'}
        )

        response.raise_for_status()

        client = sseclient.SSEClient(response)

        for event in client.events():
            if event.event == 'info':
                data = json.loads(event.data)
                print(f"Status: {data.get('status')}")
                if 'message' in data:
                    print(f"Message: {data['message']}")
                if 'result' in data:
                    print(f"Result: {data['result']}")

            elif event.event == 'data':
                data = json.loads(event.data)
                print(f"Content: {data.get('content')}")

            elif event.event == 'done':
                data = json.loads(event.data)
                print("Stream completed!")
                if 'usage' in data:
                    print(f"Usage: {data['usage']}")
                break

            elif event.event == 'error':
                data = json.loads(event.data)
                print(f"Error: {data.get('code')} - {data.get('message')}")
                if 'details' in data:
                    print(f"Details: {data['details']}")
                break

    except requests.exceptions.RequestException as e:
        print(f"Request error: {e}")
    except json.JSONDecodeError as e:
        print(f"JSON decode error: {e}")
    except Exception as e:
        print(f"Unexpected error: {e}")

# Usage
subscribe_to_task_stream('tsk_1234567890ABCDEFGHJKMNPQRST')
```

### cURL 命令行

```bash
# Basic stream subscription
curl -X POST http://localhost:8000/v1/stream \
  -H "Content-Type: application/json" \
  -d '{"taskId": "tsk_1234567890ABCDEFGHJKMNPQRST"}' \
  --no-buffer

# With proper headers
curl -X POST http://localhost:8000/v1/stream \
  -H "Content-Type: application/json" \
  -H "Accept: text/event-stream" \
  -d '{"taskId": "tsk_1234567890ABCDEFGHJKMNPQRST"}' \
  --no-buffer -v
```

### Node.js (EventSource)

```javascript
const EventSource = require('eventsource');

function subscribeToTaskStream(taskId) {
  // Note: EventSource only supports GET requests,
  // so we need to use fetch for POST requests

  const response = await fetch('/v1/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ taskId })
  });

  const reader = response.body.getReader();

  // Process stream similar to browser example above
}

// Alternative: Use fetch with ReadableStream
async function streamWithFetch(taskId) {
  const response = await fetch('/v1/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ taskId })
  });

  const reader = response.body.getReader();
  const decoder = new TextDecoder();

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    const text = decoder.decode(value);
    console.log('Received:', text);
  }
}
```

## 错误处理

### 常见错误码

| 状态码 | 错误码 | 描述 |
|--------|--------|------|
| 400 | ValidationError | 请求参数验证失败 |
| 404 | NotFound | 任务不存在或已过期 |
| 200 | OK | 任务已完成，返回缓存结果 |
| 500 | InternalError | 服务器内部错误 |

### 流式事件错误

| 事件类型 | 错误码 | 描述 |
|----------|--------|------|
| error | NotFound | 任务在流式处理中过期 |
| error | ExecutionError | 函数执行失败 |
| error | Cancelled | 客户端取消连接 |
| error | InternalError | 流式处理内部错误 |

## 最佳实践

### 1. 连接管理
- 监听连接断开事件，及时清理资源
- 实现重连机制处理网络异常
- 设置合理的超时时间

### 2. 错误处理
- 始终检查事件的 `event.type`
- 处理 `error` 事件并显示用户友好的错误信息
- 记录详细的错误日志用于调试

### 3. 性能优化
- 使用流式处理避免内存积累
- 及时处理接收到的数据块
- 考虑实现背压控制

### 4. 用户体验
- 显示进度指示器
- 实时更新内容显示
- 提供取消操作选项

## 示例流程

### 完整的翻译任务流程

1. **提交任务**
```javascript
const submitResponse = await fetch('/v1/tasks', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({
    function: 'zh2en',
    input: '你好世界'
  })
});
const { taskId } = await submitResponse.json();
```

2. **订阅流式输出**
```javascript
await subscribeToTaskStream(taskId);
```

3. **预期事件序列**
```
event: info
data: {"status": "waiting", "message": "Task queued, waiting to start"}

event: info
data: {"status": "running", "message": "Task started processing"}

event: data
data: {"content": "Hello"}

event: data
data: {"content": " world"}

event: done
data: {"status": "completed", "usage": {"prompt_tokens": 5, "completion_tokens": 3, "total_tokens": 8}}
```

## 故障排除

### 连接断开
- 检查网络连接
- 验证服务器是否正常运行
- 查看客户端错误日志

### 任务不存在
- 确认任务ID格式正确
- 检查任务是否已过期
- 验证任务提交是否成功

### 流式数据异常
- 检查JSON格式是否正确
- 验证事件类型处理逻辑
- 查看服务器端日志

### 性能问题
- 监控内存使用情况
- 检查数据传输量
- 优化数据处理逻辑