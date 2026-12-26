"""State of one agent turn. Built fresh by agent.graph.new_turn, so nothing
from an earlier turn can show up in a later one; what a conversation does
carry over is in agent.graph.Session."""
from typing import TypedDict, Optional


class RetrievedChunk(TypedDict):
    chunk_text: str
    subject_id: Optional[int]
    hadm_id: Optional[int]
    chunk_idx: int
    score: float


class Reflection(TypedDict, total=False):
    supported: Optional[bool]        # None: there was nothing to check
    unsupported_claims: list[str]
    method: str
    structural_note: Optional[str]   # from the optional external structural check
    well_formed: Optional[bool]


class AgentState(TypedDict, total=False):
    question: str
    earlier_questions: list[str]               # the user's own words only, never answers
    active_note: Optional[str]                 # admission the conversation is about
    note_filter: Optional[str]                 # admission the caller asked for; overrides the wording
    route: Optional[str]                       # "retrieve" | "dosage" | "clarify" | "direct"
    drug_name: Optional[str]
    note_id: Optional[str]                     # admission this answer comes from
    retrieved_chunks: list[RetrievedChunk]
    part_evidence: list                        # [(question part, chunks)] in hybrid answer mode
    not_mentioned: str                          # sentence naming a part the note cannot answer
    fda_result: Optional[dict]
    draft_answer: Optional[str]
    reflection: Optional[Reflection]
    final_answer: Optional[str]
    citations: list[dict]
    tool_used: Optional[str]                    # what respond_node reports to the UI
    note_confirmed: bool                        # the user has said the open folder is the right one
    choices: list[str]                          # admissions the question could mean, with a clarification
    needs_clarification: bool
    clarification_question: Optional[str]
