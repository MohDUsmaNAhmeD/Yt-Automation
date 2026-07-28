from abc import ABC, abstractmethod
from typing import Type, TypeVar
from pydantic import BaseModel

T = TypeVar('T', bound=BaseModel)

class ILLMClient(ABC):
    """
    Abstract interface for LLM clients.
    Upholds the Dependency Inversion Principle.
    """
    
    @abstractmethod
    async def generate_json(self, system_prompt: str, user_prompt: str, pydantic_model: Type[T]) -> T:
        """
        Generates a structured JSON response matching the provided Pydantic model.
        
        Args:
            system_prompt (str): The system instructions for the LLM.
            user_prompt (str): The specific user request or context.
            pydantic_model (Type[T]): The Pydantic model class to validate and return.
            
        Returns:
            T: An instance of the provided Pydantic model containing the LLM's response.
        """
        pass
