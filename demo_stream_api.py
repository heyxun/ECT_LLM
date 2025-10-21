#!/usr/bin/env python3
"""
完整的流式API演示

这个脚本演示了如何使用完整的API流程：
1. 提交任务
2. 订阅流式输出
3. 处理各种事件类型
"""

import asyncio
import json
import os
import sys
from typing import AsyncGenerator

import httpx

# 添加项目根目录到Python路径
project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, project_root)


class StreamingAPIClient:
    """流式API客户端。"""

    def __init__(self, base_url: str = "http://localhost:8000"):
        """
        初始化客户端。

        Args:
            base_url: API基础URL
        """
        self.base_url = base_url
        self.client = None

    async def __aenter__(self):
        """异步上下文管理器入口。"""
        self.client = httpx.AsyncClient(timeout=30.0)
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """异步上下文管理器出口。"""
        if self.client:
            await self.client.aclose()

    async def submit_task(self, function: str, input_text: str, options: dict = None) -> str:
        """
        提交任务。

        Args:
            function: 函数名 (zh2en, en2zh, summarize)
            input_text: 输入文本
            options: 选项参数

        Returns:
            任务ID
        """
        import ulid2

        # 生成任务ID
        task_id = f"tsk_{ulid2.generate_ulid_as_base32()}"
        url = f"{self.base_url}/v1/tasks/{function}/{task_id}"

        payload = {
            "input": input_text
        }
        if options:
            payload["options"] = options

        response = await self.client.post(url, json=payload)
        if response.status_code != 202:
            error_text = response.text
            raise Exception(f"Failed to submit task: {response.status_code} - {error_text}")

        data = response.json()
        return data["data"]["taskId"]

    async def subscribe_task_stream(self, task_id: str) -> AsyncGenerator[dict, None]:
        """
        订阅任务流式输出。

        Args:
            task_id: 任务ID

        Yields:
            解析后的事件数据
        """
        url = f"{self.base_url}/v1/stream"
        payload = {"taskId": task_id}

        async with self.client.stream(
            "POST",
            url,
            json=payload,
            headers={"Accept": "text/event-stream"}
        ) as response:
            if response.status_code != 200:
                error_text = response.text
                raise Exception(f"Failed to subscribe stream: {response.status_code} - {error_text}")

            buffer = ""
            event_type = ""

            async for chunk in response.aiter_text():
                if chunk:
                    buffer += chunk
                    lines = buffer.split('\n')
                    buffer = lines.pop() or ''

                    for line in lines:
                        line = line.strip()

                        if not line:
                            continue

                        if line.startswith('event:'):
                            event_type = line[6:].strip()
                            continue

                        if line.startswith('data:'):
                            try:
                                data_str = line[5:].strip()
                                if data_str:
                                    data = json.loads(data_str)
                                    yield {"type": event_type, "data": data}
                            except json.JSONDecodeError as e:
                                print(f"JSON解析错误: {e}")
                                continue

                        if line.startswith(':'):
                            # 心跳，忽略
                            continue


async def demo_translation_task():
    """演示翻译任务的完整流程（双向）。"""
    print("🔄 演示翻译任务流程（中英双向）")
    print("=" * 50)

    async with StreamingAPIClient() as client:
        try:
            # 1. 中译英任务
            print("\n=== 中译英任务 ===")
            chinese_text = "人工智能正在改变我们的世界。"
            print(f"📝 提交中译英任务: {chinese_text}")

            zh2en_task_id = await client.submit_task("zh2en", chinese_text)
            print(f"✅ 任务提交成功，任务ID: {zh2en_task_id}")

            print("\n📡 订阅中译英流式输出...")
            zh2en_result = ""

            async for event in client.subscribe_task_stream(zh2en_task_id):
                event_type = event["type"]
                data = event["data"]

                if event_type == "info":
                    status = data.get("status")
                    message = data.get("message", "")
                    print(f"ℹ️  状态更新: {status} - {message}")

                    if status == "completed" and "result" in data:
                        zh2en_result = data["result"]
                        print(f"🎯 最终结果: {zh2en_result}")

                elif event_type == "data":
                    content = data.get("content", "")
                    print(content, end="", flush=True)
                    zh2en_result += content

                elif event_type == "done":
                    print(f"\n✅ 中译英任务完成!")
                    if "usage" in data:
                        usage = data["usage"]
                        print(f"📊 Token使用情况: {usage}")

                elif event_type == "error":
                    code = data.get("code")
                    message = data.get("message")
                    print(f"\n❌ 错误: {code} - {message}")

            # 2. 英译中任务
            print("\n=== 英译中任务 ===")
            english_text = "Technology is reshaping how we work and live."
            print(f"📝 提交英译中任务: {english_text}")

            en2zh_task_id = await client.submit_task("en2zh", english_text)
            print(f"✅ 任务提交成功，任务ID: {en2zh_task_id}")

            print("\n📡 订阅英译中流式输出...")
            en2zh_result = ""

            async for event in client.subscribe_task_stream(en2zh_task_id):
                event_type = event["type"]
                data = event["data"]

                if event_type == "info":
                    status = data.get("status")
                    message = data.get("message", "")
                    print(f"ℹ️  状态更新: {status} - {message}")

                    if status == "completed" and "result" in data:
                        en2zh_result = data["result"]
                        print(f"🎯 最终结果: {en2zh_result}")

                elif event_type == "data":
                    content = data.get("content", "")
                    print(content, end="", flush=True)
                    en2zh_result += content

                elif event_type == "done":
                    print(f"\n✅ 英译中任务完成!")
                    if "usage" in data:
                        usage = data["usage"]
                        print(f"📊 Token使用情况: {usage}")

                elif event_type == "error":
                    code = data.get("code")
                    message = data.get("message")
                    print(f"\n❌ 错误: {code} - {message}")

            # 总结
            print(f"\n📋 翻译任务总结:")
            print(f"   中译英: {chinese_text} → {zh2en_result}")
            print(f"   英译中: {english_text} → {en2zh_result}")
            print("\n🎉 翻译任务演示完成!")

        except Exception as e:
            print(f"❌ 翻译任务失败: {e}")


async def demo_summarization_task():
    """演示摘要任务的完整流程。"""
    print("\n📝 演示摘要任务流程")
    print("=" * 50)

    async with StreamingAPIClient() as client:
        try:
            # 1. 提交摘要任务
            long_text = """
            人工智能是计算机科学的一个分支，致力于创建能够执行通常需要人类智能的任务的系统。
            机器学习是AI的核心技术之一，它使计算机能够从数据中学习并改进性能。
            深度学习使用人工神经网络来模拟人脑的工作方式。
            AI在医疗、金融、交通、娱乐等各个领域都有广泛应用。
            然而，AI也带来了伦理挑战，包括隐私问题和偏见。
            未来，AI技术将继续发展，为人类社会带来更多变革。
            """

            options = {"format": "bullets", "length": "short"}
            print(f"📝 提交摘要任务，文本长度: {len(long_text)} 字符")
            print(f"📋 选项: {options}")

            task_id = await client.submit_task("summarize", long_text, options)
            print(f"✅ 任务提交成功，任务ID: {task_id}")

            # 2. 订阅流式输出
            print("\n📡 开始订阅流式输出...")

            result_parts = []

            async for event in client.subscribe_task_stream(task_id):
                event_type = event["type"]
                data = event["data"]

                if event_type == "info":
                    status = data.get("status")
                    message = data.get("message", "")
                    print(f"ℹ️  状态更新: {status} - {message}")

                elif event_type == "data":
                    content = data.get("content", "")
                    print(content, end="", flush=True)
                    result_parts.append(content)

                elif event_type == "done":
                    print(f"\n✅ 任务完成!")
                    if "usage" in data:
                        usage = data["usage"]
                        print(f"📊 Token使用情况: {usage}")

                elif event_type == "error":
                    code = data.get("code")
                    message = data.get("message")
                    print(f"\n❌ 错误: {code} - {message}")

            print("\n🎉 摘要任务演示完成!")

        except Exception as e:
            print(f"❌ 摘要任务失败: {e}")


async def demo_error_handling():
    """演示错误处理。"""
    print("\n🚨 演示错误处理")
    print("=" * 30)

    async with StreamingAPIClient() as client:
        try:
            # 1. 尝试订阅不存在的任务
            fake_task_id = "tsk_1234567890ABCDEFGHJKMNPQRSTUVWXYZ"
            print(f"📡 尝试订阅不存在的任务: {fake_task_id}")

            # 使用单独的try-catch来捕获HTTP错误
            try:
                async with client.client.stream(
                    "POST",
                    f"{client.base_url}/v1/stream",
                    json={"taskId": fake_task_id},
                    headers={"Accept": "text/event-stream"}
                ) as response:
                    if response.status_code == 404:
                        error_text = response.text
                        print(f"✅ 成功捕获404错误: 任务不存在")
                        return
                    elif response.status_code != 200:
                        error_text = response.text
                        print(f"❌ 意外状态码: {response.status_code} - {error_text}")
                        return

                    # 尝试读取流内容
                    async for chunk in response.aiter_text():
                        if chunk.strip():
                            print(f"收到内容: {chunk.strip()}")
                            break

            except Exception as stream_error:
                print(f"✅ 成功捕获流式错误: {stream_error}")

        except Exception as e:
            print(f"❌ 错误处理演示失败: {e}")
            import traceback
            traceback.print_exc()


async def demo_reconnection_to_completed_task():
    """演示重连到已完成任务的新功能。"""
    print("\n🔄 演示重连到已完成任务")
    print("=" * 50)

    async with StreamingAPIClient() as client:
        try:
            # 1. 提交一个简单的翻译任务
            text = "人工智能"
            print(f"📝 提交翻译任务: {text}")

            task_id = await client.submit_task("zh2en", text)
            print(f"✅ 任务提交成功，任务ID: {task_id}")

            # 2. 等待任务完成并获取结果
            print("\n📡 等待任务完成...")
            result = None

            async for event in client.subscribe_task_stream(task_id):
                event_type = event["type"]
                data = event["data"]

                if event_type == "data":
                    content = data.get("content", "")
                    print(content, end="", flush=True)
                    result = data.get("content", "") + result if result else data.get("content", "")

                elif event_type == "info":
                    status = data.get("status")
                    if status == "completed" and "result" in data:
                        result = data["result"]
                        print(f"\n🎯 任务完成，结果: {result}")
                        break

                elif event_type == "done":
                    print(f"\n✅ 原始流式订阅完成!")
                    break

                elif event_type == "error":
                    print(f"\n❌ 错误: {data.get('message')}")
                    break

            # 3. 演示重连：重新订阅已完成的任务
            if result:
                print(f"\n🔄 现在演示重连功能 - 重新订阅已完成的任务...")
                print("📡 重新订阅流式输出以获取缓存结果...")

                async for event in client.subscribe_task_stream(task_id):
                    event_type = event["type"]
                    data = event["data"]

                    if event_type == "info":
                        status = data.get("status")
                        if status == "completed" and "result" in data:
                            print(f"📥 从缓存获取结果: {data['result']}")
                            print("✨ 这证明了即使任务已完成，也能重新获取完整结果!")
                        else:
                            print(f"ℹ️  状态: {status}")

                    elif event_type == "done":
                        status = data.get("status")
                        print(f"✅ 重连完成，最终状态: {status}")
                        break

                    elif event_type == "error":
                        print(f"❌ 错误: {data.get('message')}")
                        break

            print("\n🎉 重连功能演示完成!")

        except Exception as e:
            print(f"❌ 重连演示失败: {e}")


async def demo_concurrent_tasks():
    """演示并发任务处理。"""
    print("\n⚡ 演示并发任务处理")
    print("=" * 40)

    async with StreamingAPIClient() as client:
        try:
            # 创建多个任务
            tasks_data = [
                ("zh2en", "晚安，好梦。", None),
                ("en2zh", "Hello, this is a test text.", None),
                ("summarize", "人工智能技术正在快速发展，它包含了机器学习、深度学习、自然语言处理等多个分支。这些技术在医疗、金融、教育等领域都有广泛应用，正在改变我们的生活方式和工作方式。", {"format": "bullets", "length": "short"})
            ]

            print("📝 提交多个任务...")
            task_ids = []

            for func, text, opts in tasks_data:
                task_id = await client.submit_task(func, text, opts)
                task_ids.append((task_id, func, text))
                print(f"✅ {func} 任务提交成功: {task_id}")

            print("\n📡 并发订阅所有任务流...")

            # 为每个任务创建流处理协程
            async def process_task_stream(task_id: str, func_name: str, original_text: str):
                # 根据功能名称显示友好的标题
                if func_name == "zh2en":
                    display_name = "中译英"
                elif func_name == "en2zh":
                    display_name = "英译中"
                elif func_name == "summarize":
                    display_name = "文本总结"
                else:
                    display_name = func_name

                print(f"\n=== {display_name} ===")
                print(f"原始文本: {original_text}")
                print(f"处理结果: ", end="", flush=True)

                result_parts = []

                async for event in client.subscribe_task_stream(task_id):
                    event_type = event["type"]
                    data = event["data"]

                    if event_type == "data":
                        content = data.get("content", "")
                        print(content, end="", flush=True)
                        result_parts.append(content)

                    elif event_type == "info":
                        status = data.get("status")
                        if status == "completed" and "result" in data:
                            result = data["result"]
                            if not result_parts:  # 如果没有data事件，直接显示result
                                print(result)
                            break

                    elif event_type == "done":
                        print(f"\n✅ {display_name}完成!")
                        break

                    elif event_type == "error":
                        code = data.get("code")
                        message = data.get("message")
                        print(f"\n❌ {display_name}错误: {code} - {message}")
                        break

            # 并发执行所有流处理
            stream_tasks = [
                process_task_stream(task_id, func, text)
                for task_id, func, text in task_ids
            ]

            await asyncio.gather(*stream_tasks)

            print("\n🎉 并发任务演示完成!")

        except Exception as e:
            print(f"❌ 并发任务演示失败: {e}")
            import traceback
            traceback.print_exc()


async def main():
    """主演示函数。"""
    print("🚀 完整流式API演示")
    print("=" * 60)
    print()

    # 检查服务器是否运行
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get("http://localhost:8000/health")
            if response.status_code != 200:
                print("❌ 错误: 服务器未正常运行")
                print("   请确保服务器在 http://localhost:8000 上运行")
                return
    except Exception:
        print("❌ 错误: 无法连接到服务器")
        print("   请确保服务器在 http://localhost:8000 上运行")
        return

    try:
        # 演示翻译任务
        await demo_translation_task()

        # 演示摘要任务
        await demo_summarization_task()

        # 演示错误处理
        await demo_error_handling()

        # 演示重连功能
        await demo_reconnection_to_completed_task()

        # 演示并发任务
        await demo_concurrent_tasks()

        print("\n🎉 所有演示完成!")

    except KeyboardInterrupt:
        print("\n\n⏹️  演示被用户中断")
    except Exception as e:
        print(f"\n❌ 演示过程中发生错误: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())