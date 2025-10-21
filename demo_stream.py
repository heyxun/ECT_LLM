#!/usr/bin/env python3
"""
DeepSeek 流式处理演示

这个脚本演示了如何使用DeepSeek API进行流式翻译和摘要。
"""

import asyncio
import os
import sys

# 添加项目根目录到Python路径
project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, project_root)

from src.app.services.deepseek_client import DeepSeekClient
from src.app.services.deepseek_executor import DeepSeekExecutor


async def demo_streaming_translation():
    """演示流式翻译。"""
    print("🔄 演示流式中文到英文翻译")
    print("=" * 50)

    chinese_text = "人工智能正在改变我们的世界，从医疗诊断到自动驾驶，AI技术无处不在。"

    print(f"中文输入: {chinese_text}")
    print("英文输出 (实时): ", end="", flush=True)

    try:
        client = DeepSeekClient()
        executor = DeepSeekExecutor(client)

        async with client:
            async for chunk in executor.execute_function_stream("zh2en", chinese_text):
                print(chunk, end="", flush=True)

            print("\n✅ 流式翻译完成!")

    except Exception as e:
        print(f"\n❌ 翻译失败: {e}")


async def demo_streaming_summarization():
    """演示流式摘要。"""
    print("\n📝 演示流式文本摘要")
    print("=" * 50)

    long_text = """
    人工智能(AI)是计算机科学的一个分支，致力于创建能够执行通常需要人类智能的任务的系统。
    机器学习是AI的核心技术之一，它使计算机能够从数据中学习并改进性能，而无需明确编程。
    深度学习是机器学习的一个子集，使用人工神经网络来模拟人脑的工作方式。
    自然语言处理使计算机能够理解、解释和生成人类语言。
    计算机视觉使机器能够识别和解释视觉信息。
    AI在医疗、金融、交通、娱乐等各个领域都有广泛应用。
    然而，AI也带来了伦理挑战，包括隐私问题、偏见和就业影响。
    未来，AI技术将继续发展，为人类社会带来更多变革。
    """

    print(f"原文长度: {len(long_text)} 字符")
    print("摘要 (实时): ", end="", flush=True)

    try:
        client = DeepSeekClient()
        executor = DeepSeekExecutor(client)
        options = {"format": "paragraph", "length": "short"}

        async with client:
            async for chunk in executor.execute_function_stream("summarize", long_text, options):
                print(chunk, end="", flush=True)

            print("\n✅ 流式摘要完成!")

    except Exception as e:
        print(f"\n❌ 摘要失败: {e}")


async def demo_sse_parsing():
    """演示SSE解析。"""
    print("\n🔧 演示SSE解析器")
    print("=" * 30)

    from src.app.utils.sse import SSEParser, SSEEvent

    # 模拟SSE数据
    sse_data = [
        "data: {\"choices\": [{\"delta\": {\"content\": \"Hello\"}}]}\n",
        "data: {\"choices\": [{\"delta\": {\"content\": \" world\"}}]}\n",
        "data: [DONE]\n",
    ]

    parser = SSEParser()
    print("解析SSE数据流:")

    for i, line in enumerate(sse_data):
        print(f"  数据块 {i+1}: {line.strip()}")
        async for event in parser.parse_lines(_line_generator(line)):
            if event.type == "data":
                delta = SSEParser.extract_delta(event)
                print(f"    → 提取内容: '{delta}'")
            elif event.type == "done":
                print("    → 流式完成!")

    print("✅ SSE解析演示完成!")


async def _line_generator(line: str):
    """将单行转换为异步生成器。"""
    yield line


async def main():
    """主演示函数。"""
    print("🚀 DeepSeek 流式处理演示")
    print("=" * 60)
    print()

    # 检查API密钥
    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        print("❌ 错误: 请设置 DEEPSEEK_API_KEY 环境变量")
        print("   export DEEPSEEK_API_KEY='your_api_key_here'")
        return

    try:
        # 演示SSE解析
        await demo_sse_parsing()

        # 演示流式翻译
        await demo_streaming_translation()

        # 演示流式摘要
        await demo_streaming_summarization()

        print("\n🎉 所有演示完成!")

    except KeyboardInterrupt:
        print("\n\n⏹️  演示被用户中断")
    except Exception as e:
        print(f"\n❌ 演示过程中发生错误: {e}")


if __name__ == "__main__":
    asyncio.run(main())