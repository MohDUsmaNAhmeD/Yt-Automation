import os
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field

class Settings(BaseSettings):
    """Application settings, loaded from environment variables or .env file."""
    
    # LLM Settings
    mistral_api_key: str = Field(default="", description="Mistral API Key for Agents")
    
    # Plugin API Keys
    pexels_api_key: str = Field(default="", description="API key for Pexels")
    pixabay_api_key: str = Field(default="", description="API key for Pixabay")
    
    # Project Settings
    workspace_dir: str = Field(
        default=os.path.join(os.path.expanduser("~"), "DirectorAI_Projects"),
        description="Directory where project state and downloaded clips are stored"
    )
    
    # Advanced Settings
    max_concurrent_downloads: int = Field(default=3, description="Maximum number of parallel downloads")
    rate_limit_delay_seconds: float = Field(default=1.0, description="Default delay between API calls to prevent rate limiting")
    mistral_max_concurrency: int = Field(default=5, description="Maximum concurrent calls to Mistral API")
    
    # Video Processing
    auto_crop_percent: float = Field(default=0.92, description="Crop ratio to hide corner watermarks (0.92 = keeps 92% of frame)")

    # Render Engine
    # "parallel" = normalize each clip concurrently, then join (current default).
    # "filtergraph" = the original single monolithic -filter_complex pass, kept
    # as an escape hatch because a render can fail subtly rather than loudly.
    render_engine: str = Field(default="parallel", description="Render strategy: 'parallel' or 'filtergraph'")
    render_normalize_concurrency: int = Field(default=3, description="How many clips to normalize at once")
    hw_encode_enabled: bool = Field(default=True, description="Try NVENC/QSV/VideoToolbox/VAAPI before falling back to libx264")
    hw_encode_device: str = Field(default="", description="Override the hardware encoder name, e.g. 'h264_nvenc'. Empty = auto-detect")

    # Transitions
    transitions_enabled: bool = Field(default=True, description="Insert crossfades on location/time changes between beats")
    transition_duration_sec: float = Field(default=0.4, description="Default crossfade duration (0.3-0.5s reads as a scene change)")
    transition_similarity_threshold: float = Field(default=0.34, description="Visual-concept overlap above which consecutive beats are treated as continuous action (hard cut)")
    
    # Subtitles
    subtitle_mode: str = Field(default="burn", description="Mode for subtitles: 'off', 'export_only', 'burn'")
    subtitle_font: str = Field(default="Arial", description="Font name for burned subtitles")
    subtitle_font_size: int = Field(default=16, description="Font size for burned subtitles")
    subtitle_outline: int = Field(default=1, description="Outline width for text")
    subtitle_shadow: int = Field(default=1, description="Shadow depth for text")
    subtitle_margin_v: int = Field(default=20, description="Vertical margin from bottom")
    subtitle_alignment: int = Field(default=2, description="Alignment (2 = bottom center)")

    model_config = SettingsConfigDict(
        env_file=os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), ".env"),
        env_file_encoding="utf-8", 
        extra="ignore"
    )

# Global singleton for settings
settings = Settings()

def get_settings() -> Settings:
    """Dependency injection provider for settings."""
    return settings
