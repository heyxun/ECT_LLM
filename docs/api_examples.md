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

- `event: status` 表示任务状态变更
- `event: completed` 在任务成功后返回最终结果
- `event: error` 返回失败信息
- `event: done` 代表流式结束
