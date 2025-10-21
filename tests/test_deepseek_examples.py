#!/usr/bin/env python3
"""
DeepSeek integration test cases.

This test suite demonstrates and validates the DeepSeek API integration
for translation and summarization tasks.
"""

import asyncio
import json
import os
import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import pytest
from src.app.services.deepseek_client import get_deepseek_client
from src.app.services.deepseek_executor import get_deepseek_executor


class TestDeepSeekExamples:
    """Test cases demonstrating DeepSeek integration functionality."""

    @pytest.mark.asyncio
    async def test_zh2en_translation_example(self):
        """Test Chinese to English translation."""
        print("🔄 Testing Chinese to English Translation")
        print("=" * 50)

        chinese_text = "这是一个测试文本，我们将使用DeepSeek API将其翻译成英文。"
        print(f"Chinese Input: {chinese_text}")

        try:
            executor = get_deepseek_executor()
            result = await executor.execute_zh2en(chinese_text)
            print(f"English Output: {result}")

            # 验证结果不为空
            assert result is not None
            assert len(result.strip()) > 0
            print("✅ Translation test passed!")
        except Exception as e:
            pytest.fail(f"Translation test failed: {e}")

    @pytest.mark.asyncio
    async def test_en2zh_translation_example(self):
        """Test English to Chinese translation."""
        print("🔄 Testing English to Chinese Translation")
        print("=" * 50)

        english_text = "This is a test text that will be translated to Chinese using the DeepSeek API."
        print(f"English Input: {english_text}")

        try:
            # 创建新的executor实例避免事件循环问题
            from src.app.services.deepseek_executor import DeepSeekExecutor
            from src.app.services.deepseek_client import DeepSeekClient

            client = DeepSeekClient()
            executor = DeepSeekExecutor(client=client)

            async with client:
                result = await executor.execute_en2zh(english_text)
                print(f"Chinese Output: {result}")

                # 验证结果不为空
                assert result is not None
                assert len(result.strip()) > 0
                print("✅ Translation test passed!")
        except Exception as e:
            pytest.fail(f"Translation test failed: {e}")

    @pytest.mark.asyncio
    async def test_summarization_examples(self):
        """Test text summarization with different formats."""
        print("📝 Testing Text Summarization Examples")
        print("=" * 50)

        long_text = """
        Artificial Intelligence (AI) has revolutionized numerous industries and aspects of daily life.
        From healthcare diagnostics to autonomous vehicles, AI technologies are making processes more
        efficient and enabling new capabilities. Machine learning, a subset of AI, allows systems to
        learn from data and improve over time without explicit programming. Deep learning, which uses
        neural networks with multiple layers, has been particularly successful in tasks like image
        recognition, natural language processing, and game playing. However, the rapid advancement
        of AI also raises important ethical questions about privacy, bias, job displacement, and
        the future of human-machine collaboration. As we continue to develop and deploy AI systems,
        it's crucial to ensure they are designed and used responsibly, with proper safeguards and
        consideration for their societal impact.
        """

        print(f"Original Text Length: {len(long_text)} characters")
        print(f"Original Text Preview: {long_text[:100]}...\n")

        # 创建新的executor实例避免事件循环问题
        from src.app.services.deepseek_executor import DeepSeekExecutor
        from src.app.services.deepseek_client import DeepSeekClient

        client = DeepSeekClient()
        executor = DeepSeekExecutor(client=client)

        async with client:
            # Test 1: Bullet points summary
            print("1️⃣ Testing Bullet Points Summary (Short):")
            try:
                result = await executor.execute_summarize(
                    long_text,
                    {"format": "bullets", "length": "short"}
                )
                print(result)
                assert result is not None
                assert len(result.strip()) > 0
                print("✅ Bullet points summary test passed!\n")
            except Exception as e:
                pytest.fail(f"Bullet points summary test failed: {e}")

            # Test 2: Paragraph summary
            print("2️⃣ Testing Paragraph Summary (Medium):")
            try:
                result = await executor.execute_summarize(
                    long_text,
                    {"format": "paragraph", "length": "medium"}
                )
                print(result)
                assert result is not None
                assert len(result.strip()) > 0
                print("✅ Paragraph summary test passed!\n")
            except Exception as e:
                pytest.fail(f"Paragraph summary test failed: {e}")

            # Test 3: JSON structured summary
            print("3️⃣ Testing JSON Structured Summary (Long):")
            try:
                result = await executor.execute_summarize(
                    long_text,
                    {"format": "json_struct", "length": "long"}
                )
                try:
                    json_result = json.loads(result)
                    print(json.dumps(json_result, indent=2, ensure_ascii=False))

                    # 验证JSON结构
                    assert "title" in json_result
                    assert "summary" in json_result
                    print("✅ JSON structured summary test passed!\n")
                except json.JSONDecodeError:
                    print(f"Raw result: {result}")
                    pytest.fail("Result is not valid JSON format")
            except Exception as e:
                pytest.fail(f"JSON structured summary test failed: {e}")

    @pytest.mark.asyncio
    async def test_direct_client_usage(self):
        """Test direct client usage for advanced scenarios."""
        print("🔧 Testing Direct Client Usage")
        print("=" * 50)

        try:
            # 创建新的客户端实例避免事件循环问题
            from src.app.services.deepseek_client import DeepSeekClient

            client = DeepSeekClient()

            # Custom chat completion
            messages = [
                {
                    "role": "system",
                    "content": "You are a helpful assistant. Respond briefly and clearly."
                },
                {
                    "role": "user",
                    "content": "What is the capital of France?"
                }
            ]

            print("Sending custom chat completion request...")

            async with client:
                response = await client.chat_completion(
                    messages=messages,
                    temperature=0.7,
                    max_tokens=100
                )

                if response and response.get("choices"):
                    content = response["choices"][0]["message"]["content"]
                    print(f"AI Response: {content}")
                    print(f"Usage: {response.get('usage', {})}")

                    # 验证响应
                    assert content is not None
                    assert len(content.strip()) > 0
                    print("✅ Direct client usage test passed!")
                else:
                    pytest.fail("No response received from client")

        except Exception as e:
            pytest.fail(f"Direct client usage test failed: {e}")

    @pytest.mark.asyncio
    async def test_error_handling(self):
        """Test error handling scenarios."""
        print("⚠️  Testing Error Handling")
        print("=" * 50)

        try:
            executor = get_deepseek_executor()

            # Test unsupported function
            print("Testing unsupported function...")
            with pytest.raises(ValueError, match="Unsupported function"):
                await executor.execute_function("unsupported_function", "test", {})

            print("✅ Error handling test passed!")

        except Exception as e:
            pytest.fail(f"Error handling test failed: {e}")

    def test_configuration_check(self):
        """Test configuration setup."""
        print("🔍 Testing Configuration Check")
        print("=" * 30)

        api_key = os.getenv("DEEPSEEK_API_KEY")
        if not api_key:
            print("❌ DEEPSEEK_API_KEY environment variable is not set!")
            print("Please set your DeepSeek API key:")
            print("export DEEPSEEK_API_KEY='your_api_key_here'")
            pytest.skip("DeepSeek API key not configured")
            return

        if api_key.startswith("sk-"):
            print("✅ DeepSeek API key is configured")
        else:
            print("⚠️  API key format seems unusual (should start with 'sk-')")

        api_base = os.getenv("DEEPSEEK_API_BASE", "https://api.deepseek.com/v1")
        print(f"📡 API Base URL: {api_base}")

        model = os.getenv("MODEL_NAME", "deepseek-chat")
        print(f"🤖 Model: {model}")

        timeout = os.getenv("TIMEOUT_MS", "30000")
        print(f"⏱️  Timeout: {timeout}ms")

        print("✅ Configuration check completed")


class TestPromptConstructor:
    """Test prompt construction logic."""

    def test_zh2en_prompt_construction(self):
        """Test Chinese to English translation prompt construction."""
        from src.app.services.deepseek_executor import PromptConstructor

        text = "你好世界"
        messages = PromptConstructor.build_zh2en_prompt(text)

        assert len(messages) == 2
        assert messages[0]["role"] == "system"
        assert "Chinese to English translator" in messages[0]["content"]
        assert messages[1]["role"] == "user"
        assert "请将以下中文翻译成英文：" in messages[1]["content"]
        assert text in messages[1]["content"]

        print("✅ zh2en prompt construction test passed")

    def test_en2zh_prompt_construction(self):
        """Test English to Chinese translation prompt construction."""
        from src.app.services.deepseek_executor import PromptConstructor

        text = "Hello world"
        messages = PromptConstructor.build_en2zh_prompt(text)

        assert len(messages) == 2
        assert messages[0]["role"] == "system"
        assert "英中翻译" in messages[0]["content"]
        assert messages[1]["role"] == "user"
        assert "Please translate the following English to Chinese:" in messages[1]["content"]
        assert text in messages[1]["content"]

        print("✅ en2zh prompt construction test passed")

    def test_summarize_prompt_chinese_input(self):
        """Test summarization prompt construction for Chinese input."""
        from src.app.services.deepseek_executor import PromptConstructor

        text = "这是一段很长的中文文本，需要被总结成更简洁的形式。"
        messages = PromptConstructor.build_summarize_prompt(text, "bullets", "short")

        assert len(messages) == 2
        assert messages[0]["role"] == "system"
        assert "文本总结专家" in messages[0]["content"]
        assert "使用项目符号" in messages[0]["content"]
        assert "2-3句话" in messages[0]["content"]
        assert "用中文回答" in messages[0]["content"]
        assert messages[1]["role"] == "user"
        assert "请总结以下内容：" in messages[1]["content"]
        assert text in messages[1]["content"]

        print("✅ Chinese summarization prompt construction test passed")

    def test_summarize_prompt_english_input(self):
        """Test summarization prompt construction for English input."""
        from src.app.services.deepseek_executor import PromptConstructor

        text = "This is a long English text that needs to be summarized."
        messages = PromptConstructor.build_summarize_prompt(text, "paragraph", "medium")

        assert len(messages) == 2
        assert messages[0]["role"] == "system"
        assert "text summarizer" in messages[0]["content"]
        assert "cohesive paragraph" in messages[0]["content"]
        assert "1-2 paragraphs" in messages[0]["content"]
        assert "Respond in English" in messages[0]["content"]
        assert messages[1]["role"] == "user"
        assert "Please summarize the following text:" in messages[1]["content"]
        assert text in messages[1]["content"]

        print("✅ English summarization prompt construction test passed")


if __name__ == "__main__":
    print("🚀 Running DeepSeek Integration Test Suite")
    print("=" * 60)
    print()

    # Run specific tests
    pytest.main([__file__, "-v", "-s"])