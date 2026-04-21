"""Language Model (LLM) management and text generation.

This module handles model loading, initialization, and text generation
using vLLM for high-throughput concurrent inference.
"""

import os
import importlib
import asyncio
from uuid import uuid4
from typing import Any, AsyncIterator, Optional

import torch

from ..config import Config


class LLMManager:
    """Manages the language model and generation engine.
    
    This class handles the initialization and configuration of the LLM,
    including device management, quantization options, and text generation.
    
    Attributes:
        model_name: Name of the model to load.
        engine: The initialized vLLM engine.
    """
    
    def __init__(
        self,
        model_name: Optional[str] = None,
        use_quantization: bool = False,
        quantization_config: Optional[Any] = None,
    ) -> None:
        """Initialize the LLM manager.
        
        Args:
            model_name: Name of the model to load. Defaults to Config.model_name.
            use_quantization: Reserved for backward compatibility. Ignored by vLLM.
            quantization_config: Reserved for backward compatibility. Ignored by vLLM.
        """
        self.model_name = model_name or Config.model_name
        
        # Set CUDA memory configuration
        os.environ["PYTORCH_CUDA_ALLOC_CONF"] = Config.pytorch_cuda_alloc_conf
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

        if use_quantization or quantization_config is not None:
            print("Note: Quantization arguments are ignored when using vLLM.")

        self.engine = self._load_engine()
        
        print(f"LLM initialized on device: {Config.get_device()}")

    def _load_engine(self) -> Any:
        """Load and configure the vLLM async engine."""
        if not torch.cuda.is_available():
            raise RuntimeError("vLLM requires CUDA. No GPU device was detected.")

        try:
            vllm_module = importlib.import_module("vllm")
            AsyncEngineArgs = getattr(vllm_module, "AsyncEngineArgs")
            AsyncLLMEngine = getattr(vllm_module, "AsyncLLMEngine")
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "vLLM is not installed. Install it with: pip install vllm==0.7.2"
            ) from exc

        tensor_parallel_size = max(1, torch.cuda.device_count())
        gpu_memory_utilization = float(
            os.getenv("VLLM_GPU_MEMORY_UTILIZATION", "0.90")
        )

        engine_args = AsyncEngineArgs(
            model=self.model_name,
            trust_remote_code=True,
            dtype="float16",
            tensor_parallel_size=tensor_parallel_size,
            gpu_memory_utilization=gpu_memory_utilization,
            max_model_len=Config.max_length,
        )
        return AsyncLLMEngine.from_engine_args(engine_args)

    async def stream_generate_response(
        self,
        prompt: str,
        max_length: Optional[int] = None,
        temperature: Optional[float] = None,
        do_sample: bool = True,
        top_k: int = 10,
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        """Stream generated text chunks for a prompt."""
        max_tokens = max_length or Config.max_new_tokens
        temperature = temperature if temperature is not None else Config.temperature

        if not do_sample:
            temperature = 0.0
            top_k = -1

        vllm_module = importlib.import_module("vllm")
        SamplingParams = getattr(vllm_module, "SamplingParams")

        sampling_params = SamplingParams(
            max_tokens=max_tokens,
            temperature=temperature,
            top_k=top_k,
            top_p=kwargs.pop("top_p", 0.95),
            stop=kwargs.pop("stop", None),
        )

        request_id = str(uuid4())
        result_stream = self.engine.generate(prompt, sampling_params, request_id)

        previous_text = ""
        async for request_output in result_stream:
            if not request_output.outputs:
                continue

            current_text = request_output.outputs[0].text
            delta = current_text[len(previous_text):]
            previous_text = current_text

            if delta:
                yield delta

    async def _generate_response_async(
        self,
        prompt: str,
        max_length: Optional[int] = None,
        temperature: Optional[float] = None,
        do_sample: bool = True,
        top_k: int = 10,
        **kwargs: Any,
    ) -> str:
        """Generate a full response string asynchronously."""
        chunks = []
        async for chunk in self.stream_generate_response(
            prompt=prompt,
            max_length=max_length,
            temperature=temperature,
            do_sample=do_sample,
            top_k=top_k,
            **kwargs,
        ):
            chunks.append(chunk)
        return "".join(chunks)
    
    def generate(
        self,
        prompt: str,
        max_length: Optional[int] = None,
        temperature: Optional[float] = None,
        do_sample: bool = True,
        top_k: int = 10,
        **kwargs: Any,
    ) -> str:
        """Generate text from a prompt.
        
        Args:
            prompt: Input text prompt.
            max_length: Maximum length of generated text.
            temperature: Sampling temperature.
            do_sample: Whether to use sampling.
            top_k: Top-k sampling parameter.
            **kwargs: Additional generation parameters.
            
        Returns:
            Generated text string.
        """
        generated = asyncio.run(
            self._generate_response_async(
                prompt=prompt,
                max_length=max_length,
                temperature=temperature,
                do_sample=do_sample,
                top_k=top_k,
                **kwargs,
            )
        )

        # Keep backward-compatible behavior with the previous HF pipeline output.
        return f"{prompt}{generated}"
    
    def generate_response(
        self,
        prompt: str,
        max_length: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> str:
        """Generate a response from a prompt, extracting only the new text.
        
        Args:
            prompt: Input text prompt.
            max_length: Maximum length of generated text.
            temperature: Sampling temperature.
            
        Returns:
            Generated response text (without the original prompt).
        """
        response = asyncio.run(
            self._generate_response_async(
                prompt=prompt,
                max_length=max_length,
                temperature=temperature,
            )
        )
        return response.strip()
