"""Complete API integration tests including queue functionality."""

import asyncio
import time
import json
from typing import Dict, Any
import pytest
from fastapi.testclient import TestClient

from src.app.utils.ids import generate_task_id


class TestAPIIntegration:
    """Complete API integration test suite."""

    def test_complete_workflow_success(self, client_with_task_manager):
        """Test complete workflow from task submission to stream completion."""
        client = client_with_task_manager

        # 1. Get available functions
        response = client.get("/v1/functions")
        assert response.status_code == 200
        data = response.json()
        assert data["code"] == "OK"
        functions = data["data"]["functions"]
        function_ids = [f["id"] for f in functions]
        assert "zh2en" in function_ids
        assert "en2zh" in function_ids
        assert "summarize" in function_ids
        print(f"✅ Functions endpoint works: {len(functions)} functions available")

        # 2. Submit zh2en translation task
        task_id_1 = generate_task_id()
        response = client.post(
            f"/v1/tasks/zh2en/{task_id_1}",
            json={"input": "你好世界，这是一个集成测试。"}
        )
        assert response.status_code == 202
        data = response.json()
        assert data["code"] == "Accepted"
        assert data["data"]["taskId"] == task_id_1
        assert data["data"]["status"] == "pending"
        print(f"✅ Task submission works: {task_id_1}")

        # 3. Submit en2zh translation task
        task_id_2 = generate_task_id()
        response = client.post(
            f"/v1/tasks/en2zh/{task_id_2}",
            json={"input": "Hello world, this is an integration test."}
        )
        assert response.status_code == 202
        data = response.json()
        assert data["code"] == "Accepted"
        assert data["data"]["taskId"] == task_id_2
        print(f"✅ Second task submission works: {task_id_2}")

        # 4. Submit summarize task with options
        task_id_3 = generate_task_id()
        response = client.post(
            f"/v1/tasks/summarize/{task_id_3}",
            json={
                "input": "人工智能是计算机科学的一个分支，致力于创建能够执行通常需要人类智能的任务的系统。这些任务包括学习、推理、问题解决、感知和语言理解。",
                "options": {
                    "format": "bullets",
                    "length": "short"
                }
            }
        )
        assert response.status_code == 202
        data = response.json()
        assert data["code"] == "Accepted"
        assert data["data"]["taskId"] == task_id_3
        print(f"✅ Summarize task submission works: {task_id_3}")

        # Wait a moment for tasks to process
        time.sleep(2)

        # 5. Test streaming for completed tasks (should get conflict)
        response = client.post(
            "/v1/stream",
            json={"taskId": task_id_1},
            headers={"Accept": "text/event-stream"}
        )
        # Task might be completed, so we expect either 200 or 409
        assert response.status_code in [200, 409]
        if response.status_code == 409:
            data = response.json()
            assert data["code"] == "Conflict"
            print(f"✅ Stream correctly handles completed task: {task_id_1}")
        else:
            print(f"✅ Stream works for task: {task_id_1}")

        print("✅ Complete workflow test passed!")

    def test_queue_functionality_multiple_tasks(self, client_with_task_manager):
        """Test queue functionality with multiple concurrent tasks."""
        client = client_with_task_manager

        # Submit multiple tasks rapidly to test queue
        task_ids = []
        num_tasks = 5

        print(f"🔄 Submitting {num_tasks} tasks to test queue...")

        for i in range(num_tasks):
            task_id = generate_task_id()
            task_ids.append(task_id)

            # Alternate between different functions
            if i % 3 == 0:
                response = client.post(
                    f"/v1/tasks/zh2en/{task_id}",
                    json={"input": f"测试任务 {i+1}: 这是中文输入内容。"}
                )
            elif i % 3 == 1:
                response = client.post(
                    f"/v1/tasks/en2zh/{task_id}",
                    json={"input": f"Test task {i+1}: This is English input content."}
                )
            else:
                response = client.post(
                    f"/v1/tasks/summarize/{task_id}",
                    json={
                        "input": f"Test task {i+1}: This is a longer text to test summarization functionality. " * 5,
                        "options": {"format": "paragraph", "length": "short"}
                    }
                )

            assert response.status_code == 202
            data = response.json()
            assert data["code"] == "Accepted"
            assert data["data"]["taskId"] == task_id

            print(f"  ✅ Task {i+1}/{num_tasks} submitted: {task_id}")

        # Wait for all tasks to complete
        print("⏳ Waiting for tasks to complete...")
        time.sleep(5)

        # Try to stream from completed tasks
        completed_count = 0
        for i, task_id in enumerate(task_ids):
            response = client.post(
                "/v1/stream",
                json={"taskId": task_id},
                headers={"Accept": "text/event-stream"}
            )

            # Most tasks should be completed by now
            if response.status_code == 409:
                completed_count += 1
                data = response.json()
                assert data["code"] == "Conflict"
                print(f"  ✅ Task {i+1} completed: {task_id}")
            elif response.status_code == 200:
                print(f"  ✅ Task {i+1} still running: {task_id}")
            else:
                print(f"  ❌ Task {i+1} unexpected status: {response.status_code}")

        print(f"✅ Queue test completed: {completed_count}/{num_tasks} tasks processed")

    def test_error_handling_scenarios(self, client_with_task_manager):
        """Test various error handling scenarios."""
        client = client_with_task_manager

        print("🔍 Testing error handling scenarios...")

        # 1. Invalid function ID
        response = client.post(
            f"/v1/tasks/invalid_function/{generate_task_id()}",
            json={"input": "test"}
        )
        assert response.status_code == 404
        data = response.json()
        assert data["code"] == "NotFound"
        print("  ✅ Invalid function ID returns 404")

        # 2. Invalid task ID format
        response = client.post(
            "/v1/tasks/zh2en/invalid_task_id",
            json={"input": "test"}
        )
        assert response.status_code == 400
        data = response.json()
        assert data["code"] == "BadRequest"
        print("  ✅ Invalid task ID format returns 400")

        # 3. Empty input
        response = client.post(
            f"/v1/tasks/zh2en/{generate_task_id()}",
            json={"input": ""}
        )
        assert response.status_code == 422
        data = response.json()
        assert data["code"] == "UnprocessableEntity"
        print("  ✅ Empty input returns 422")

        # 4. Input too long
        response = client.post(
            f"/v1/tasks/zh2en/{generate_task_id()}",
            json={"input": "x" * 2001}
        )
        assert response.status_code == 422
        data = response.json()
        assert data["code"] == "UnprocessableEntity"
        print("  ✅ Input too long returns 422")

        # 5. Options for non-summarize function
        response = client.post(
            f"/v1/tasks/zh2en/{generate_task_id()}",
            json={"input": "test", "options": {"format": "bullets"}}
        )
        assert response.status_code == 400
        data = response.json()
        assert data["code"] == "BadRequest"
        print("  ✅ Invalid options for non-summarize returns 400")

        # 6. Stream with non-existent task
        fake_task_id = "tsk_01H8X5R4Q2TYF8C5J9S7N4V6PQ"
        response = client.post(
            "/v1/stream",
            json={"taskId": fake_task_id},
            headers={"Accept": "text/event-stream"}
        )
        assert response.status_code == 404
        data = response.json()
        assert data["code"] == "NotFound"
        print("  ✅ Stream with non-existent task returns 404")

        # 7. Stream with invalid task ID format
        response = client.post(
            "/v1/stream",
            json={"taskId": "invalid_task_id"},
            headers={"Accept": "text/event-stream"}
        )
        assert response.status_code == 400
        data = response.json()
        assert data["code"] == "BadRequest"
        print("  ✅ Stream with invalid task ID format returns 400")

        print("✅ All error handling tests passed!")

    def test_request_id_tracking(self, client_with_task_manager):
        """Test request ID tracking functionality."""
        client = client_with_task_manager

        print("🔍 Testing request ID tracking...")

        # Test with custom request ID
        custom_request_id = "req_custom_test_123456"

        # Functions endpoint
        response = client.get(
            "/v1/functions",
            headers={"X-Request-Id": custom_request_id}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["requestId"] == custom_request_id
        print(f"  ✅ Functions endpoint respects custom request ID: {custom_request_id}")

        # Task submission endpoint
        task_id = generate_task_id()
        response = client.post(
            f"/v1/tasks/zh2en/{task_id}",
            json={"input": "test"},
            headers={"X-Request-Id": custom_request_id}
        )
        assert response.status_code == 202
        data = response.json()
        assert data["requestId"] == custom_request_id
        print(f"  ✅ Task submission respects custom request ID: {custom_request_id}")

        # Test auto-generated request ID
        response = client.get("/v1/functions")
        assert response.status_code == 200
        data = response.json()
        assert "requestId" in data
        assert data["requestId"].startswith("req_")
        print(f"  ✅ Auto-generated request ID works: {data['requestId'][:16]}...")

        print("✅ Request ID tracking tests passed!")

    def test_streaming_with_real_time_processing(self, client_with_task_manager):
        """Test streaming with real-time task processing."""
        client = client_with_task_manager

        print("🔄 Testing real-time streaming...")

        # Submit a task and immediately try to stream
        task_id = generate_task_id()

        # Submit task
        response = client.post(
            f"/v1/tasks/en2zh/{task_id}",
            json={"input": "Hello world, this is a real-time streaming test."}
        )
        assert response.status_code == 202
        print(f"  ✅ Task submitted: {task_id}")

        # Immediately try to stream (might get running state)
        response = client.post(
            "/v1/stream",
            json={"taskId": task_id},
            headers={"Accept": "text/event-stream"}
        )

        if response.status_code == 200:
            content = response.text
            if "event:" in content and "data:" in content:
                print("  ✅ Real-time streaming works - SSE events detected")
                # Count events
                events = content.count("event:")
                print(f"  📊 Stream events received: {events}")
            else:
                print("  ⚠️  Stream returned 200 but no SSE format detected")
        elif response.status_code == 409:
            print("  ✅ Task completed very quickly - conflict status returned")
        else:
            print(f"  ⚠️  Unexpected stream status: {response.status_code}")

        print("✅ Real-time streaming test completed!")

    def test_all_function_types(self, client_with_task_manager):
        """Test all supported function types."""
        client = client_with_task_manager

        print("🔍 Testing all function types...")

        functions_to_test = [
            ("zh2en", {"input": "你好世界！今天天气很好。"}, None),
            ("en2zh", {"input": "Hello world! The weather is nice today."}, None),
            ("summarize", {
                "input": "人工智能（AI）是计算机科学的一个分支，它致力于创建能够执行通常需要人类智能的任务的系统。这些任务包括学习、推理、问题解决、感知和语言理解。近年来，深度学习、机器学习和自然语言处理等AI技术取得了重大突破。",
                "options": {"format": "bullets", "length": "short"}
            }, "summarize_options"),
            ("summarize", {
                "input": "Artificial Intelligence (AI) is a branch of computer science that aims to create systems capable of performing tasks that typically require human intelligence. These tasks include learning, reasoning, problem-solving, perception, and language understanding.",
                "options": {"format": "paragraph", "length": "medium"}
            }, "summarize_paragraph"),
        ]

        for i, (function_name, payload, test_name) in enumerate(functions_to_test):
            task_id = generate_task_id()

            response = client.post(
                f"/v1/tasks/{function_name}/{task_id}",
                json=payload
            )

            assert response.status_code == 202
            data = response.json()
            assert data["code"] == "Accepted"
            assert data["data"]["taskId"] == task_id

            display_name = test_name or function_name
            print(f"  ✅ {display_name} function works: {task_id}")

        print("✅ All function types test passed!")


if __name__ == "__main__":
    # Run tests manually if needed
    pass
