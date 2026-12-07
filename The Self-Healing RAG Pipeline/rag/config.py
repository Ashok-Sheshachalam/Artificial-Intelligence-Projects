"""Read and validate runtime settings."""
import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

@dataclass(frozen=True)
class Settings:
    generator_model: str = 'gpt-4o-mini'
    critic_model: str = 'gpt-4o-mini'
    embedding_model: str = 'text-embedding-3-small'
    max_retries: int = 2
    top_k: int = 2
    knowledge_dir: Path = ROOT / 'knowledge_base'

    def __post_init__(self):
        if not 0 <= self.max_retries <= 5:
            raise ValueError('MAX_RETRIES must be between 0 and 5')
        if not 1 <= self.top_k <= 20:
            raise ValueError('TOP_K must be between 1 and 20')

    @classmethod
    def from_env(cls):
        from dotenv import load_dotenv
        load_dotenv(ROOT / '.env')
        return cls(generator_model=os.getenv('GENERATOR_MODEL', 'gpt-4o-mini'),
                   critic_model=os.getenv('CRITIC_MODEL', 'gpt-4o-mini'),
                   embedding_model=os.getenv('EMBEDDING_MODEL', 'text-embedding-3-small'),
                   max_retries=int(os.getenv('MAX_RETRIES', '2')),
                   top_k=int(os.getenv('TOP_K', '2')))
