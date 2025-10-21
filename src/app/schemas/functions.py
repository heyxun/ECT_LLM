"""Function metadata schemas and utilities."""


from pydantic import BaseModel, Field


class FunctionLimits(BaseModel):
    """Function limits."""

    input_max_chars: int = Field(default=2000, description="Maximum input characters")


class FunctionOptions(BaseModel):
    """Available options for functions."""

    format: list[str] = Field(
        default=["bullets", "paragraph", "title_and_paragraph", "json_struct"],
        description="Available format options"
    )
    length: list[str] = Field(
        default=["short", "medium", "long"],
        description="Available length options"
    )


class FunctionInfo(BaseModel):
    """Function information."""

    id: str = Field(..., description="Function ID")
    name: str = Field(..., description="Function display name")
    description: str = Field(..., description="Function description")
    limits: FunctionLimits = Field(..., description="Function limits")
    streamable: bool = Field(default=True, description="Whether function supports streaming")
    options: FunctionOptions | None = Field(default=None, description="Available options")


def get_supported_functions() -> list[FunctionInfo]:
    """Get list of supported functions."""
    return [
        FunctionInfo(
            id="zh2en",
            name="中文转英文",
            description="将中文文本翻译为英文",
            limits=FunctionLimits(input_max_chars=2000),
            streamable=True,
        ),
        FunctionInfo(
            id="en2zh",
            name="英文转中文",
            description="将英文文本翻译为中文",
            limits=FunctionLimits(input_max_chars=2000),
            streamable=True,
        ),
        FunctionInfo(
            id="summarize",
            name="文本总结",
            description="对文本进行要点式或段落式总结；输出语言随输入语言自动匹配",
            limits=FunctionLimits(input_max_chars=2000),
            streamable=True,
            options=FunctionOptions(
                format=["bullets", "paragraph", "title_and_paragraph", "json_struct"],
                length=["short", "medium", "long"]
            ),
        ),
    ]


def get_function_by_id(function_id: str) -> FunctionInfo:
    """Get function by ID, raise error if not found."""
    functions = get_supported_functions()
    for func in functions:
        if func.id == function_id:
            return func
    raise ValueError(f"Unsupported function: {function_id}")