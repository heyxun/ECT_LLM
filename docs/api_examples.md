# API 使用示例

本文提供使用 `curl` 体验核心接口的示例，默认服务运行在 `http://127.0.0.1:8000`。

## 获取能力列表

```bash
curl -s http://127.0.0.1:8000/v1/functions | jq
```

## 提交翻译任务

```bash
TASK_ID="tsk_$(python -c 'import ulid2; print(ulid2.generate_ulid_as_base32())')"

curl -s -X POST "http://127.0.0.1:8000/v1/tasks/zh2en/${TASK_ID}" \
  -H "Content-Type: application/json" \
  -d '{"input": "你好世界，这是一个示例请求。"}' | jq
```

## 提交摘要任务

```bash
TASK_ID="tsk_$(python -c 'import ulid2; print(ulid2.generate_ulid_as_base32())')"

curl -s -X POST "http://127.0.0.1:8000/v1/tasks/summarize/${TASK_ID}" \
  -H "Content-Type: application/json" \
  -d '{
        "input": "This text will be summarized into bullet points.",
        "options": {"format": "bullets", "length": "short"}
      }' | jq
```

## 订阅流式结果

```bash
curl -N -X POST "http://127.0.0.1:8000/v1/stream" \
  -H "Content-Type: application/json" \
  -H "Accept: text/event-stream" \
  -d "{\"taskId\": \"${TASK_ID}\"}"
```

### 事件类型说明

- `event: info` 表示任务状态变更（waiting/running/completed）
- `event: data` 包含增量文本内容（实时流式时）
- `event: error` 返回失败信息
- `event: done` 代表流式结束

### 重连示例

如果连接断开或任务已完成，可以重新订阅获取最终结果：

```bash
# 等待任务完成后，再次订阅
curl -N -X POST "http://127.0.0.1:8000/v1/stream" \
  -H "Content-Type: application/json" \
  -H "Accept: text/event-stream" \
  -d "{\"taskId\": \"${TASK_ID}\"}"
```

对于已完成任务，会立即返回缓存的结果：

```
event: info
data: {"status":"completed","result":"这是完整的任务结果"}

event: done
data: {"status":"completed"}
```
