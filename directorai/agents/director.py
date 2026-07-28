import logging
import math
from typing import List, Optional
from pydantic import BaseModel, Field
import uuid

from directorai.core.models import Beat, Script
from directorai.agents.base import ILLMClient
from directorai.agents.story_analyst import NarrativeChunk

logger = logging.getLogger(__name__)

# Maximum number of chunks to send in a single LLM call.
# LLMs reliably count up to ~15 items; beyond that, off-by-N errors are common.
_BATCH_SIZE = 15


class DirectorOutput(BaseModel):
    reasoning: Optional[str] = Field(
        default=None,
        description=(
            "Step-by-step chain of thought analyzing story continuity, "
            "shot variety, and entity persistence across the entire sequence "
            "before finalizing concepts."
        ),
    )
    visual_concepts: List[str] = Field(
        description="A list of visual concepts mapping 1:1 to the input narrative chunks"
    )


class DirectorAgent:
    """
    Takes narrative chunks and assigns high-quality visual concepts to each,
    acting like a master documentary editor.

    Internally the chunks are processed in small batches (≤ _BATCH_SIZE) so
    that the LLM is never asked to count more items than it can reliably handle.
    Any residual count mismatch after batching is reconciled gracefully instead
    of crashing the whole pipeline.
    """

    def __init__(self, llm_client: ILLMClient):
        self.llm = llm_client

        self.system_prompt = """\
You are an Elite Master Documentary Director and Senior Video Editor with an unparalleled eye for cinematic storytelling.
Your job is to read a sequence of narrative chunks and envision the ABSOLUTE PERFECT B-roll visual sequence. You must think like a world-class filmmaker.

CRITICAL DIRECTIVES FOR 1000x BETTER VISUALS:
1. Deep Semantic Understanding: Do not just read the literal words. Understand the subtext, the emotion, and the core subject of the chunk. If the chunk is about "the harsh realities of startup life", the visual should not be "man typing on computer" (boring), it should be "exhausted entrepreneur drinking coffee alone in dark office at 3AM, cinematic lighting".
2. Subject-Action-Environment (SAE) Formula: Every visual concept MUST explicitly define the Subject, what they are doing (Action), and where they are (Environment).
3. Highly Descriptive Keywords: Stock footage search engines need rich keywords. Instead of "car driving", use "sleek sports car speeding down coastal highway at sunset, drone shot".
4. Visual Continuity: Ensure the shots flow logically. If chunk 1 is "forest", chunk 2 shouldn't randomly jump to "desert" unless the story demands it.
5. NO Text, NO UI, NO Talking Heads: Pure, immersive, high-quality cinematic B-roll only.
6. Abstract Metaphors: If the text is abstract (e.g., "the mind is a complex web"), translate it into a concrete visual metaphor (e.g., "glowing neural network connecting in dark space, CGI animation").
7. LITERAL ENTITY NAMES: Always include the exact species, animal, or object name in the visual concept. If the script mentions "orcas", the concept MUST say "orca" or "killer whale" — never just "marine animal" or "ocean creature". Stock footage search relies on specific entity names.

Instructions:
1. Use `reasoning` to deeply analyze the emotional tone and narrative arc before writing concepts.
2. Provide EXACTLY one `visual_concept` per chunk. 
3. Your concepts will be directly used to search for premium stock footage. Make them vivid, specific, and highly descriptive.
"""

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _make_user_prompt(self, script: Script, batch: List[NarrativeChunk]) -> str:
        chunks_text = "\n".join(
            [f"Chunk {c.order_index}: {c.narrative_text}" for c in batch]
        )
        return (
            f"Project: {script.title}\n"
            f"Overall Script Context:\n{script.raw_text}\n\n"
            f"You are processing a batch of {len(batch)} chunk(s). "
            f"Your `visual_concepts` list MUST contain exactly {len(batch)} item(s).\n\n"
            f"--- BATCH TO PROCESS ---\n"
            f"{chunks_text}"
        )

    async def _plan_batch(
        self, script: Script, batch: List[NarrativeChunk]
    ) -> List[str]:
        """
        Calls the LLM for a single batch and returns the visual_concepts list.
        If the count still mismatches (model hallucination), reconcile instead
        of crashing: truncate extras or pad with a generic fallback.
        """
        user_prompt = self._make_user_prompt(script, batch)

        result = await self.llm.generate_json(
            system_prompt=self.system_prompt,
            user_prompt=user_prompt,
            pydantic_model=DirectorOutput,
        )

        concepts = result.visual_concepts
        expected = len(batch)

        if len(concepts) == expected:
            return concepts

        # --- Reconciliation ---
        if len(concepts) > expected:
            logger.warning(
                "Director Agent returned %d concepts for a batch of %d — "
                "truncating extras.",
                len(concepts),
                expected,
            )
            return concepts[:expected]

        # len(concepts) < expected: pad missing slots with a descriptive fallback
        logger.warning(
            "Director Agent returned %d concepts for a batch of %d — "
            "padding %d missing slot(s) with fallback concepts.",
            len(concepts),
            expected,
            expected - len(concepts),
        )
        while len(concepts) < expected:
            missing_index = len(concepts)
            fallback_chunk = batch[missing_index]
            concepts.append(
                f"Cinematic B-roll illustrating: {fallback_chunk.narrative_text[:80]}"
            )
        return concepts

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def plan_shots(self, script: Script, chunks: List[NarrativeChunk]) -> List[Beat]:
        """
        Processes chunks through the LLM — in small batches — to generate
        visual concepts, returning fully formed Beats.
        """
        num_batches = math.ceil(len(chunks) / _BATCH_SIZE)
        logger.info(
            "Director Agent: planning %d chunks in %d batch(es) of ≤%d.",
            len(chunks),
            num_batches,
            _BATCH_SIZE,
        )

        all_concepts: List[str] = []
        for batch_idx in range(num_batches):
            start = batch_idx * _BATCH_SIZE
            end = start + _BATCH_SIZE
            batch = chunks[start:end]

            logger.info(
                "Director Agent: processing batch %d/%d (chunks %d–%d)...",
                batch_idx + 1,
                num_batches,
                batch[0].order_index,
                batch[-1].order_index,
            )
            batch_concepts = await self._plan_batch(script, batch)
            all_concepts.extend(batch_concepts)

        # Final sanity check after all batches
        if len(all_concepts) != len(chunks):
            # This should be mathematically impossible after reconciliation,
            # but guard anyway.
            logger.error(
                "Post-batch concept count mismatch: %d concepts vs %d chunks. "
                "Padding/truncating to recover.",
                len(all_concepts),
                len(chunks),
            )
            if len(all_concepts) > len(chunks):
                all_concepts = all_concepts[: len(chunks)]
            else:
                while len(all_concepts) < len(chunks):
                    idx = len(all_concepts)
                    all_concepts.append(
                        f"Cinematic B-roll: {chunks[idx].narrative_text[:80]}"
                    )

        # Build Beat objects
        beats = []
        for i, chunk in enumerate(chunks):
            beat = Beat(
                id=str(uuid.uuid4()),
                script_id=script.id,
                order_index=chunk.order_index,
                narrative_text=chunk.narrative_text,
                visual_concept=all_concepts[i],
            )
            beats.append(beat)

        logger.info("Director Agent: shot planning complete — %d beats generated.", len(beats))
        return beats
