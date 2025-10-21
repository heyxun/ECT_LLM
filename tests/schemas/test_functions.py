"""Test function schemas."""

import pytest

from src.app.schemas.functions import (
    FunctionInfo,
    FunctionLimits,
    FunctionOptions,
    get_function_by_id,
    get_supported_functions,
)


class TestFunctionLimits:
    """Test FunctionLimits schema."""

    def test_default_limits(self):
        """Test default limits."""
        limits = FunctionLimits()
        assert limits.input_max_chars == 2000

    def test_custom_limits(self):
        """Test custom limits."""
        limits = FunctionLimits(input_max_chars=1000)
        assert limits.input_max_chars == 1000


class TestFunctionOptions:
    """Test FunctionOptions schema."""

    def test_default_options(self):
        """Test default options."""
        options = FunctionOptions()
        assert "bullets" in options.format
        assert "short" in options.length

    def test_custom_options(self):
        """Test custom options."""
        options = FunctionOptions(
            format=["custom1", "custom2"],
            length=["large", "small"]
        )
        assert options.format == ["custom1", "custom2"]
        assert options.length == ["large", "small"]


class TestFunctionInfo:
    """Test FunctionInfo schema."""

    def test_minimal_function(self):
        """Test minimal function definition."""
        func = FunctionInfo(
            id="test",
            name="Test Function",
            description="A test function",
            limits=FunctionLimits()
        )
        assert func.id == "test"
        assert func.name == "Test Function"
        assert func.streamable is True
        assert func.options is None

    def test_function_with_options(self):
        """Test function with options."""
        options = FunctionOptions()
        func = FunctionInfo(
            id="summarize",
            name="Summarize",
            description="Text summarization",
            limits=FunctionLimits(),
            streamable=True,
            options=options
        )
        assert func.options is not None
        assert "bullets" in func.options.format


class TestGetSupportedFunctions:
    """Test get_supported_functions function."""

    def test_returns_list(self):
        """Test that function returns a list."""
        functions = get_supported_functions()
        assert isinstance(functions, list)
        assert len(functions) > 0

    def test_contains_expected_functions(self):
        """Test that expected functions are present."""
        functions = get_supported_functions()
        function_ids = [func.id for func in functions]

        assert "zh2en" in function_ids
        assert "en2zh" in function_ids
        assert "summarize" in function_ids

    def test_functions_are_valid(self):
        """Test that all returned functions are valid."""
        functions = get_supported_functions()
        for func in functions:
            assert isinstance(func, FunctionInfo)
            assert func.id
            assert func.name
            assert func.description
            assert isinstance(func.limits, FunctionLimits)

    def test_summarize_has_options(self):
        """Test that summarize function has options."""
        functions = get_supported_functions()
        summarize_func = next((f for f in functions if f.id == "summarize"), None)

        assert summarize_func is not None
        assert summarize_func.options is not None
        assert "bullets" in summarize_func.options.format
        assert "short" in summarize_func.options.length

    def test_translation_functions_no_options(self):
        """Test that translation functions don't have options."""
        functions = get_supported_functions()
        zh2en_func = next((f for f in functions if f.id == "zh2en"), None)
        en2zh_func = next((f for f in functions if f.id == "en2zh"), None)

        assert zh2en_func is not None
        assert zh2en_func.options is None
        assert en2zh_func is not None
        assert en2zh_func.options is None


class TestGetFunctionById:
    """Test get_function_by_id function."""

    def test_get_existing_function(self):
        """Test getting existing function."""
        func = get_function_by_id("zh2en")
        assert func.id == "zh2en"
        assert func.name == "中文转英文"

    def test_get_nonexistent_function(self):
        """Test getting nonexistent function."""
        with pytest.raises(ValueError, match="Unsupported function"):
            get_function_by_id("nonexistent")

    def test_all_functions_accessible(self):
        """Test that all supported functions are accessible by ID."""
        functions = get_supported_functions()
        for func in functions:
            retrieved = get_function_by_id(func.id)
            assert retrieved.id == func.id
            assert retrieved.name == func.name