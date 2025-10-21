#!/usr/bin/env python3
"""
Manual API testing script to verify all endpoints against a running dev server.
"""

import json
import os
import time
from contextlib import contextmanager

import httpx
import ulid2

BASE_URL = os.getenv("ECT_LLM_BASE_URL", "http://127.0.0.1:8000")
DEFAULT_TIMEOUT = float(os.getenv("ECT_LLM_HTTP_TIMEOUT", "10"))
STREAM_TIMEOUT = float(os.getenv("ECT_LLM_STREAM_TIMEOUT", "20"))


@contextmanager
def create_client():
    """Create an HTTP client for talking to the running API."""
    with httpx.Client(base_url=BASE_URL, timeout=DEFAULT_TIMEOUT) as client:
        yield client


def read_stream_events(client: httpx.Client, task_id: str, max_duration: float = STREAM_TIMEOUT):
    """Subscribe to stream endpoint and collect events without hanging forever."""
    headers = {"Accept": "text/event-stream"}
    events: list[tuple[str, str]] = []
    start = time.monotonic()

    try:
        with client.stream(
            "POST",
            "/v1/stream",
            json={"taskId": task_id},
            headers=headers,
            timeout=STREAM_TIMEOUT,
        ) as response:
            if response.status_code != 200:
                return response.status_code, events

            buffer: dict[str, str] = {}
            for line in response.iter_lines():
                if time.monotonic() - start > max_duration:
                    events.append(("timeout", "stream exceeded max duration"))
                    break

                if not line:
                    if buffer:
                        event_name = buffer.get("event", "message")
                        data = buffer.get("data", "")
                        events.append((event_name, data))
                        if event_name in {"done", "completed", "error", "cancelled"}:
                            break
                        buffer = {}
                    continue

                if line.startswith("event:"):
                    buffer["event"] = line[6:].strip()
                elif line.startswith("data:"):
                    buffer["data"] = line[5:].strip()

            return 200, events
    except httpx.ReadTimeout:
        events.append(("timeout", "read timeout"))
        return 200, events
    except httpx.HTTPError as exc:
        return f"error:{exc}", events


def parse_event_payload(payload: str):
    """Attempt to parse JSON payloads, otherwise return raw string."""
    payload = payload.strip()
    if not payload:
        return payload

    try:
        return json.loads(payload)
    except json.JSONDecodeError:
        return payload


def test_api_endpoints():
    """Test all API endpoints against a running dev server."""
    print("🚀 Starting comprehensive API endpoint testing...")
    print(f"   Target base URL: {BASE_URL}")

    with create_client() as client:
        # Test 1: GET /v1/functions
        print("\n1️⃣ Testing GET /v1/functions...")
        response = client.get("/v1/functions")
        print(f"   Status: {response.status_code}")
        if response.status_code == 200:
            data = response.json()
            print(f"   ✅ Functions endpoint works: {len(data['data']['functions'])} functions")
            print(f"   Functions: {[f['id'] for f in data['data']['functions']]}")
        else:
            print(f"   ❌ Functions endpoint failed: {response.text}")
            return

        # Test 2: Submit multiple tasks to test queue
        print("\n2️⃣ Testing queue functionality...")
        task_ids = []

        submissions = [
            ("zh2en", {"input": "你好世界，这是队列测试。"}),
            ("en2zh", {"input": "Hello world, queue test."}),
            (
                "summarize",
                {
                    "input": "This is a longer text for testing summarization in the queue. " * 3,
                    "options": {"format": "bullets", "length": "short"},
                },
            ),
        ]

        for function_id, payload in submissions:
            task_id = "tsk_" + ulid2.generate_ulid_as_base32()
            response = client.post(f"/v1/tasks/{function_id}/{task_id}", json=payload)
            print(f"   {function_id} task: Status {response.status_code}")
            if response.status_code == 202:
                task_ids.append(task_id)
                data = response.json()
                print(f"   ✅ Task accepted: {data['data']['taskId']}")
            else:
                print(f"   ❌ {function_id} task failed: {response.text}")

        print(f"\n   📊 Submitted {len(task_ids)} tasks to queue")

        # Test 3: Wait for processing and test streaming
        print("\n3️⃣ Testing streaming and task completion...")
        time.sleep(3)

        completed_count = 0
        for i, task_id in enumerate(task_ids, start=1):
            status, events = read_stream_events(client, task_id)
            if status == 409:
                completed_count += 1
                print(f"   ✅ Task {i} ({task_id}) already completed")
                continue

            if status != 200:
                print(f"   ❌ Task {i} ({task_id}) stream request failed: {status}")
                continue

            if not events:
                print(f"   ⚠️  Task {i} ({task_id}) returned no SSE events")
                continue

            parsed_events = [(name, parse_event_payload(data)) for name, data in events]
            print(f"   🔄 Task {i} ({task_id}) streaming events: {parsed_events}")

            terminal_event = next((name for name, _ in events if name in {"completed", "done", "error"}), None)
            if terminal_event == "completed":
                completed_count += 1

        print(f"\n   📈 Queue processing results: {completed_count}/{len(task_ids)} tasks completed")

        # Test 4: Error handling scenarios
        print("\n4️⃣ Testing error handling...")

        response = client.post("/v1/tasks/invalid_func/test_id", json={"input": "test"})
        print(f"   Invalid function: Status {response.status_code} (expected 404)")

        response = client.post("/v1/tasks/zh2en/invalid_id", json={"input": "test"})
        print(f"   Invalid task ID: Status {response.status_code} (expected 400)")

        response = client.post("/v1/tasks/zh2en/tsk_test_empty", json={"input": ""})
        print(f"   Empty input: Status {response.status_code} (expected 422)")

        response = client.post(
            "/v1/stream",
            json={"taskId": "tsk_nonexistent"},
            headers={"Accept": "text/event-stream"},
            timeout=5.0,
        )
        print(f"   Stream non-existent task: Status {response.status_code} (expected 404)")

        # Test 5: Request ID tracking
        print("\n5️⃣ Testing request ID tracking...")
        custom_request_id = "req_custom_manual_test"
        response = client.get("/v1/functions", headers={"X-Request-Id": custom_request_id})
        if response.status_code == 200:
            data = response.json()
            if data.get("requestId") == custom_request_id:
                print(f"   ✅ Custom request ID respected: {custom_request_id}")
            else:
                print(f"   ❌ Request ID not respected: got {data.get('requestId')}")

        print("\n🎉 Manual API testing completed!")

if __name__ == "__main__":
    test_api_endpoints()
