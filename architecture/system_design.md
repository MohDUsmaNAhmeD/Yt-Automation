# DirectorAI - System Architecture

This document serves as the master architectural blueprint for DirectorAI. It will be updated iteratively as the system evolves.

## 1. Folder Structure
The project is structured to enforce separation of concerns, ensuring that domain logic is isolated from external frameworks and infrastructure.

```text
DirectorAI/
├── architecture/              # Architecture decision records and diagrams (updated each phase)
├── directorai/
│   ├── core/                  # Domain entities, interfaces, and enums — zero external dependencies
│   │   └── models.py          # Script, Beat, SearchQuery, VideoCandidate, SelectedClip
│   ├── agents/                # LLM integration and prompt strategies
│   │   ├── base.py            # ILLMClient abstract interface
│   │   ├── mistral_client.py  # Mistral Large implementation with caching
│   │   ├── story_analyst.py   # Breaks script into NarrativeChunks
│   │   ├── director.py        # Assigns visual concepts to each chunk → Beats
│   │   └── researcher.py      # Generates progressive SearchQuery objects per Beat
│   ├── plugins/               # Extensible video source integrations
│   │   ├── base.py            # ISourcePlugin interface + PluginManager
│   │   └── mock_source.py     # Deterministic mock for testing (no real API needed)
│   ├── pipeline/              # Workflow orchestration
│   │   ├── project_brain.py   # State machine: init → analyze → plan → search → review
│   │   ├── retrieval.py       # Progressive search execution across all plugins
│   │   └── ranking.py         # Metadata-based scoring and Top-5 selection
│   └── infrastructure/        # I/O: database, caching, config
│       ├── config.py          # pydantic-settings: all config from env/.env
│       ├── database.py        # SQLAlchemy + SQLite state persistence
│       └── cache.py           # File-based LLM response caching
├── tests/                     # Unit and Integration tests
├── test_phase1.py             # End-to-end mock test for Phase 1
├── test_phase2.py             # End-to-end mock test for Phases 1 & 2
├── pyproject.toml
└── README.md
```

## 2. Module Responsibilities
*   **`core`**: Pure Pydantic domain models. Zero dependencies on external APIs, ORMs, or frameworks.
*   **`agents`**: All LLM communication lives here. Receives `core` types as input and always returns `core` types. Never touches the database.
*   **`plugins`**: Each plugin knows one thing — how to talk to its source API and convert the response to a `VideoCandidate`. Nothing else.
*   **`pipeline`**: Orchestrates data flow between layers. `ProjectBrain` is the state machine. `RetrievalService` coordinates progressive search. `RankingService` scores candidates.
*   **`infrastructure`**: All I/O — disk, database, HTTP configuration. No business logic lives here.

## 3. Services
1.  **`LLMClientService`** (`agents/base.py`, `agents/mistral_client.py`): `ILLMClient` interface + Mistral implementation with JSON-mode enforcement, Pydantic validation, and file-based response caching.
2.  **`StoryAnalystService`** (`agents/story_analyst.py`): Breaks the raw script into sequential `NarrativeChunk` objects without dropping any words.
3.  **`DirectorAgentService`** (`agents/director.py`): Maps each chunk to a cinematography-focused `visual_concept`. Returns fully formed `Beat` domain models.
4.  **`ResearchAgentService`** (`agents/researcher.py`): Translates a `Beat.visual_concept` into 5 progressive `SearchQuery` objects (Exact → Generic).
5.  **`PluginManagerService`** (`plugins/base.py`): Registers plugins and fans out search queries concurrently with `asyncio.gather`. Isolates per-plugin failures via `return_exceptions=True`.
6.  **`RetrievalService`** (`pipeline/retrieval.py`): Implements the progressive search loop — executes queries level by level and stops early once 5 ranked candidates are found.
7.  **`RankingService`** (`pipeline/ranking.py`): Scores candidates using title/tag token overlap against the query keywords. Deduplicates by `source_id`. Applies a hard penalty for sub-2-second clips.
8.  **`ProjectBrainService`** (`pipeline/project_brain.py`): State machine persisting each transition (`initialized` → `analyzing` → `planning` → `phase_1_completed` → `searching` → `awaiting_review` → `review_completed`) to SQLite. Provides the interactive Top-5 review CLI prompt.
9.  **`DownloadService`** *(Phase 3)*: Asynchronous download with resume capability.
10. **`FFmpegService`** *(Phase 3)*: Trims selected clips to 2–4 seconds.

## 4. Data Models

```mermaid
classDiagram
    class Script {
        +String id
        +String raw_text
    }
    class Beat {
        +String id
        +String script_id
        +Int order_index
        +String narrative_text
        +String visual_concept
    }
    class SearchQuery {
        +String id
        +String beat_id
        +ProgressionLevel level
        +String query_text
    }
    class ProgressionLevel {
        <<enumeration>>
        EXACT_BRAND
        EXACT_PRODUCT
        EXACT_FACTORY
        INDUSTRY
        RELATED_CONCEPT
        GENERIC
    }
    class VideoCandidate {
        +String id
        +String source_name
        +String url
        +Float duration
        +Float score
    }
    
    Script "1" *-- "*" Beat : contains
    Beat "1" *-- "3..*" SearchQuery : generates
    SearchQuery "1" *-- "*" VideoCandidate : yields
```

## 5. Event Flow

```mermaid
sequenceDiagram
    participant User
    participant ProjectBrain
    participant Agents
    participant Retrieval
    participant Sources
    participant FFmpeg

    User->>ProjectBrain: Submit Script
    ProjectBrain->>Agents: Analyze & Plan (Story Analyst + Director)
    Agents-->>ProjectBrain: Return List of Beats (Shot Plan)
    
    loop For Each Beat
        ProjectBrain->>Agents: Generate Queries (Research Agent)
        Agents-->>ProjectBrain: Return Progressive Queries
        ProjectBrain->>Retrieval: Search & Rank
        Retrieval->>Sources: Execute Queries (Pexels, YouTube...)
        Sources-->>Retrieval: Raw Results
        Retrieval->>Retrieval: Rank top 5 candidates
        Retrieval-->>ProjectBrain: Top 5 Candidates
    end

    ProjectBrain->>User: Present Top 5 per Beat
    User->>ProjectBrain: Selects 1 Candidate per Beat
    
    ProjectBrain->>FFmpeg: Download & Trim Selected Clips
    FFmpeg-->>User: Output Folder Ready
```

## 6. Dependency Graph

```mermaid
graph TD
    UI[UI / CLI Layer] --> Pipeline[Pipeline Orchestration]
    Pipeline --> Agents[Agent Layer]
    Pipeline --> Plugins[Plugin Layer]
    Pipeline --> Infra[Infrastructure Layer]
    
    Agents --> Core[Core Domain]
    Plugins --> Core
    Infra --> Core
    
    Agents --> Mistral[Mistral API]
    Plugins --> ExternalAPIs[Pexels, YouTube APIs]
    Infra --> SQLite[SQLite DB]
    Infra --> DiskCache[File System Cache]
```

## 7. Class Diagrams (Core Plugin Architecture)

```mermaid
classDiagram
    class ISourcePlugin {
        <<interface>>
        +search(query: SearchQuery) List~VideoCandidate~
        +download(candidate: VideoCandidate, path: str) bool
    }
    class PexelsPlugin {
        -String api_key
        +search(query: SearchQuery) List~VideoCandidate~
        +download(candidate: VideoCandidate, path: str) bool
    }
    class YouTubePlugin {
        -String api_key
        +search(query: SearchQuery) List~VideoCandidate~
        +download(candidate: VideoCandidate, path: str) bool
    }
    class PluginManager {
        -List~ISourcePlugin~ plugins
        +register_plugin(plugin: ISourcePlugin)
        +execute_search(query: SearchQuery) List~VideoCandidate~
    }

    ISourcePlugin <|-- PexelsPlugin
    ISourcePlugin <|-- YouTubePlugin
    PluginManager o-- ISourcePlugin : manages
```

## 8. Future Extensibility
*   **Plugin System**: Adding a new source (e.g., Getty Images) only requires creating a new class implementing `ISourcePlugin` and registering it with the `PluginManager`. The rest of the system remains untouched.
*   **LLM Agnosticism**: The `Agents` layer uses Mistral Large today, but by defining an `ILLMClient` interface, we can swap Mistral for Claude or GPT-4 in the future by just injecting a new client implementation.
*   **UI Decoupling**: The core logic is entirely decoupled from the UI. A CLI, a local web server (FastAPI), or a native Desktop App (PySide) can all interact with the `ProjectBrainService` without changing underlying business logic.

## 9. Risks
*   **YouTube Rate Limiting/Blocking**: Web scraping or using `yt-dlp` can result in IP bans. **Mitigation**: Implement exponential backoff, robust caching, and support authenticated proxy routing in the `Infrastructure` layer if needed.
*   **LLM Context Windows & Parsing**: Large scripts may exceed context limits or result in malformed JSON. **Mitigation**: The `StoryAnalystService` must chunk scripts efficiently, and we must enforce strict JSON schema validation with automatic retry on parsing failure.
*   **State Corruption**: If the app crashes during a download, the database might hold an incorrect state. **Mitigation**: Use transactional SQLite writes and a strict State Machine (`pending` -> `downloading` -> `trimming` -> `completed`) to ensure recovery.

## 10. Why Each Decision Follows SOLID

1.  **S - Single Responsibility Principle**: Every service has one job. The `FFmpegService` knows nothing about LLMs; it only trims video. The `StoryAnalyst` knows nothing about Pexels; it only parses text.
2.  **O - Open/Closed Principle**: The search functionality is open for extension (add new plugins) but closed for modification (you don't edit `RetrievalService` to add a new source).
3.  **L - Liskov Substitution Principle**: The `PluginManager` treats all plugins as `ISourcePlugin`. Whether it's `PexelsPlugin` or `YouTubePlugin`, calling `.search()` behaves identically and returns a standard `List[VideoCandidate]`.
4.  **I - Interface Segregation Principle**: We don't force all plugins to implement unnecessary methods. If a plugin doesn't support direct download, the interface allows it to yield a URL to be handled by a generic downloader.
5.  **D - Dependency Inversion Principle**: High-level modules (`Pipeline`) do not depend on low-level modules (`Mistral API`, `SQLite`). Instead, both depend on abstractions (`ILLMClient`, `IStateStore`) defined in the `Core`, and specific implementations are injected at runtime via Dependency Injection.
