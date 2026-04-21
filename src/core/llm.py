"""Language Model (LLM) management and text generation.

This module handles model loading, initialization, and text generation
using Hugging Face transformers.
"""

import os
import torch
import transformers
from typing import Tuple, Dict, Any, Optional
from transformers import (
    AutoTokenizer,
    AutoModelForCausalLM,
    BitsAndBytesConfig,
    pipeline as hf_pipeline,
)

from ..config import Config


class LLMManager:
    """Manages the language model, tokenizer, and generation pipeline.
    
    This class handles the initialization and configuration of the LLM,
    including device management, quantization options, and text generation.
    
    Attributes:
        model_name: Name of the model to load.
        tokenizer: The tokenizer for the model.
        model: The loaded language model.
        pipeline: The text generation pipeline.
    """
    
    def __init__(
        self,
        model_name: Optional[str] = None,
        use_quantization: bool = False,
        quantization_config: Optional[BitsAndBytesConfig] = None,
    ) -> None:
        """Initialize the LLM manager.
        
        Args:
            model_name: Name of the model to load. Defaults to Config.model_name.
            use_quantization: Whether to use quantization for model loading.
            quantization_config: Custom quantization configuration.
        """
        self.model_name = model_name or Config.model_name
        
        # Set CUDA memory configuration
        os.environ["PYTORCH_CUDA_ALLOC_CONF"] = Config.pytorch_cuda_alloc_conf
        torch.cuda.empty_cache()
        
        # Initialize tokenizer and model
        self.tokenizer, self.model = self._load_model(
            use_quantization=use_quantization,
            quantization_config=quantization_config,
        )
        
        # Create generation pipeline
        self.pipeline = self._create_pipeline()
        
        print(f"LLM initialized on device: {Config.get_device()}")
    
    def _load_model(
        self,
        use_quantization: bool = False,
        quantization_config: Optional[BitsAndBytesConfig] = None,
    ) -> Tuple[AutoTokenizer, AutoModelForCausalLM]:
        """Load the tokenizer and model.
        
        Args:
            use_quantization: Whether to use quantization.
            quantization_config: Custom quantization configuration.
            
        Returns:
            Tuple of (tokenizer, model).
        """
        # Load tokenizer
        tokenizer = AutoTokenizer.from_pretrained(self.model_name)
        
        # Load model configuration
        model_config = transformers.AutoConfig.from_pretrained(
            self.model_name,
            trust_remote_code=True,
            max_new_tokens=Config.max_new_tokens,
        )
        
        # Prepare quantization config if needed
        q_config = None
        if use_quantization:
            if quantization_config is None:
                q_config = BitsAndBytesConfig(
                    load_in_4bit=True,
                    bnb_4bit_compute_dtype=torch.bfloat16,
                    bnb_4bit_quant_type="nf4",
                )
            else:
                q_config = quantization_config
        
        # Load model
        model = AutoModelForCausalLM.from_pretrained(
            self.model_name,
            config=model_config,
            quantization_config=q_config,
            device_map="auto",
            torch_dtype=torch.float16,
        )
        
        return tokenizer, model
    
    def _create_pipeline(self) -> hf_pipeline:
        """Create the text generation pipeline.
        
        Returns:
            Configured text generation pipeline.
        """
        pipeline = hf_pipeline(
            "text-generation",
            model=self.model,
            tokenizer=self.tokenizer,
            torch_dtype=torch.float16,
            max_length=512,
            device_map="auto",
        )
        return pipeline
    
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
        max_length = max_length or Config.max_length
        temperature = temperature or Config.temperature
        
        response = self.pipeline(
            prompt,
            max_length=max_length,
            do_sample=do_sample,
            temperature=temperature,
            top_k=top_k,
            eos_token_id=self.tokenizer.eos_token_id,
            **kwargs,
        )
        
        return response[0]['generated_text']
    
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
        generated_text = self.generate(
            prompt=prompt,
            max_length=max_length,
            temperature=temperature,
        )
        
        # Extract only the generated part (remove the prompt)
        response = generated_text[len(prompt):].strip()
        return response
