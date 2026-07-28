from enum import Enum
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field

class Script(BaseModel):
    """Represents the complete input script provided by the user."""
    id: str = Field(description="Unique identifier for the script/project")
    raw_text: str = Field(description="The complete raw text of the documentary script")
    title: Optional[str] = Field(default=None, description="Optional title of the project")

class Beat(BaseModel):
    """A visual segment or 'beat' extracted from the script by the Story Analyst."""
    id: str
    script_id: str
    order_index: int = Field(description="The sequential order of this beat in the script")
    narrative_text: str = Field(description="The portion of the script this beat covers")
    visual_concept: str = Field(description="Director Agent's description of what should be shown")
    start_time: Optional[float] = Field(default=None, description="Audio alignment start time")
    end_time: Optional[float] = Field(default=None, description="Audio alignment end time")

class SearchProgressionLevel(str, Enum):
    """Levels of search progression, from most specific to most generic."""
    HYPER_SPECIFIC = "hyper_specific"
    PRIMARY_SUBJECT = "primary_subject"
    SECONDARY_SUBJECT = "secondary_subject"
    THEMATIC_SETTING = "thematic_setting"
    GENERIC_FALLBACK = "generic_fallback"

class SearchQuery(BaseModel):
    """A specific search query generated for a beat at a specific progression level."""
    id: str
    beat_id: str
    level: SearchProgressionLevel
    query_text: str = Field(description="The actual string to search for")
    keywords: List[str] = Field(default_factory=list, description="Extracted keywords for ranking")

class VideoCandidate(BaseModel):
    """A candidate video returned by a search source plugin."""
    id: str
    source_name: str = Field(description="e.g., 'pexels', 'internet_archive'")
    source_id: str = Field(description="The ID provided by the source")
    query_id: str
    title: str
    description: Optional[str] = None
    url: str = Field(description="The webpage or API endpoint for the video")
    download_url: Optional[str] = Field(default=None, description="Direct download URL if available")
    thumbnail_url: Optional[str] = None
    duration_seconds: float
    width: int
    height: int
    fps: Optional[float] = None
    tags: List[str] = Field(default_factory=list)
    license_type: Optional[str] = None
    score: float = Field(default=0.0, description="Relevance score assigned by the RankingService")

class SelectedClip(BaseModel):
    """The final clip selected by the user for download and trimming."""
    id: str
    candidate_id: str
    beat_id: str
    start_time_sec: float = Field(default=0.0, description="Where to start the trim")
    duration_sec: float = Field(default=3.0, description="Duration of the trimmed clip (2-4s)")
    local_path: Optional[str] = Field(default=None, description="Path where the trimmed file is saved")
    status: str = Field(default="pending", description="Status: pending, downloading, trimming, completed, failed")

class Effect(BaseModel):
    id: str
    type: str  # e.g., "color_grade", "zoom", "speed"
    params: Dict[str, Any] = Field(default_factory=dict)

class Transition(BaseModel):
    id: str
    type: str  # e.g., "fade", "cross dissolve", "wipe"
    duration: float = Field(default=0.5)

class Caption(BaseModel):
    id: str
    text: str
    start_time: float
    end_time: float
    style: Dict[str, Any] = Field(default_factory=dict)

class TimelineItem(BaseModel):
    """Stable timeline item data model for multi-track video editor."""
    timelineItemId: str
    trackId: str = Field(default="video-1")
    assetId: Optional[str] = None
    candidateId: Optional[str] = None
    beatId: Optional[str] = None
    title: Optional[str] = None
    startTime: float = Field(default=0.0)
    duration: float = Field(default=3.0)
    sourceStartTime: float = Field(default=0.0)
    cachePath: Optional[str] = None
    downloadStatus: str = Field(default="pending")  # pending, downloading, ready, error
    confidence: float = Field(default=1.0)
    effects: List[Effect] = Field(default_factory=list)
    transitions: List[Transition] = Field(default_factory=list)
    captions: List[Caption] = Field(default_factory=list)

class TimelineClip(BaseModel):
    """Domain model for an assembled timeline clip."""
    beat_id: str
    source_path: str
    in_point: float
    out_point: float
    timeline_start: float
    timeline_end: float
    track: str = "video"
    transition_in: Optional[Transition] = Field(
        default=None,
        description=(
            "Transition from the previous clip into this one. None means a hard cut. "
            "When set, (out_point - in_point) is longer than the timeline slot by the "
            "transition duration: that extra material is the handle the crossfade "
            "consumes, so adding a transition never shortens the timeline or desyncs "
            "the voiceover."
        )
    )

class Timeline(BaseModel):
    """Internal Domain model for the overall assembled timeline."""
    clips: List[TimelineClip] = Field(default_factory=list)
    voiceover_path: Optional[str] = None

class ProjectSettings(BaseModel):
    aspect_ratio: str = Field(default="16:9")
    fps: int = Field(default=30)
    width: int = Field(default=1920)
    height: int = Field(default=1080)
    export_format: str = Field(default="mp4")

class ProjectState(BaseModel):
    project_id: str
    title: str = Field(default="Untitled Project")
    status: str = Field(default="draft")
    script: Optional[Script] = None
    beats: List[Beat] = Field(default_factory=list)
    candidates_by_beat: Dict[str, List[VideoCandidate]] = Field(default_factory=dict)
    timeline: List[TimelineItem] = Field(default_factory=list)
    downloads: List[Dict[str, Any]] = Field(default_factory=list)
    render: Dict[str, Any] = Field(default_factory=dict)
    settings: ProjectSettings = Field(default_factory=ProjectSettings)
    version: int = Field(default=1)

class TimelineCommandRequest(BaseModel):
    project_id: str
    command: str
    params: Dict[str, Any] = Field(default_factory=dict)

class AgentActionRequest(BaseModel):
    project_id: str
    instruction: str
    context: Dict[str, Any] = Field(default_factory=dict)

