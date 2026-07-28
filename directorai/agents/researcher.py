from typing import List, Optional
from pydantic import BaseModel, Field
import uuid

from directorai.core.models import Beat, SearchQuery, SearchProgressionLevel
from directorai.agents.base import ILLMClient

class QueryOutput(BaseModel):
    query_text: str = Field(description="The exact text to type into a search engine")
    keywords: List[str] = Field(description="5-7 keywords describing the visual for ranking purposes")

class ResearcherOutput(BaseModel):
    hyper_specific: QueryOutput = Field(description="The exact literal scene (e.g. 'orca chasing great white shark')")
    primary_subject: QueryOutput = Field(description="The main subject alone (e.g. 'orca pod underwater')")
    secondary_subject: QueryOutput = Field(description="The secondary subject alone (e.g. 'great white shark swimming')")
    thematic_setting: QueryOutput = Field(description="The setting or environment (e.g. 'deep blue ocean sunlight')")
    generic_fallback: QueryOutput = Field(description="Very broad, safe literal fallback (e.g. 'ocean water underwater')")

class ResearchAgent:
    """
    Translates a Beat's visual concept into a series of progressive search queries.
    """
    def __init__(self, llm_client: ILLMClient):
        self.llm = llm_client
        
        self.system_prompt = """
        You are a Master Stock Footage Researcher.
        Given a Director's "visual concept" for a documentary beat, you must generate 5 search queries ranging from hyper-specific to very broad.
        
        The goal is "Progressive Searching": if the exact scene isn't found, we fall back to the primary subject, then the secondary subject, and finally a generic setting.
        
        Rules:
        1. Queries should be optimized for licensed stock and archive libraries: Pexels, Pixabay, Wikimedia Commons, and the Internet Archive.
        2. CRITICAL: The `query_text` MUST be extremely short (1-4 words maximum). Never use full sentences or long descriptions.
        3. Do not include camera instructions (e.g., 'drone shot', 'slow motion', 'medium underwater shot') in the main query_text, as stock sites often fail on those. Extract only the literal subjects.
        4. CRITICAL: The `keywords` array MUST contain literal, physical visual descriptors (e.g., "orca", "shark", "ocean") extracted from the visual concept. Do not use abstract emotions like "tension" or "fear". The Ranking Service relies on these keywords to score visual relevance.
        5. CRITICAL: NEVER use overly generic unrelated words like "water", "pixel", "background" unless they are the primary visual subject. Generic words destroy stock footage relevance.
        6. CRITICAL: The hyper_specific query MUST name the exact species, object, or scene (e.g., "orca hunting shark" not "marine predator"). The primary_subject MUST be the main entity alone (e.g., "orca pod"). The secondary_subject MUST be the secondary entity alone (e.g., "great white shark").
        """

    async def generate_queries(
        self, 
        beat: Beat, 
        story_context: Optional[str] = None,
        full_script_text: Optional[str] = None
    ) -> List[SearchQuery]:
        """
        Processes a beat through the LLM to generate progressive search queries.
        Uses compact story_context (or full_script_text fallback) for background context.
        """
        context_str = story_context or full_script_text or ""
        script_context_block = f"Story Context:\n{context_str}\n\n" if context_str else ""
        user_prompt = (
            f"{script_context_block}"
            f"Current Beat Narrative: {beat.narrative_text}\n\n"
            f"Director's Visual Concept: {beat.visual_concept}\n\n"
            f"Generate progressive search queries for stock footage that closely matches this specific visual concept "
            f"and is consistent with the overall documentary topic above."
        )
        
        result: ResearcherOutput = await self.llm.generate_json(
            system_prompt=self.system_prompt,
            user_prompt=user_prompt,
            pydantic_model=ResearcherOutput
        )
        
        queries = []
        
        # Map the LLM output to our SearchQuery domain models
        mapping = {
            SearchProgressionLevel.HYPER_SPECIFIC: result.hyper_specific,
            SearchProgressionLevel.PRIMARY_SUBJECT: result.primary_subject,
            SearchProgressionLevel.SECONDARY_SUBJECT: result.secondary_subject,
            SearchProgressionLevel.THEMATIC_SETTING: result.thematic_setting,
            SearchProgressionLevel.GENERIC_FALLBACK: result.generic_fallback,
        }
        
        for level, output in mapping.items():
            sq = SearchQuery(
                id=str(uuid.uuid4()),
                beat_id=beat.id,
                level=level,
                query_text=output.query_text,
                keywords=output.keywords
            )
            queries.append(sq)
            
        return queries
