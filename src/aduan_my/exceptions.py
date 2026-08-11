"""Application-specific exception hierarchy."""


class AduanMYError(Exception):
    """Base class for errors deliberately exposed by AduanMY."""


class ConfigurationError(AduanMYError):
    """Raised when application configuration is absent or invalid."""


class DomainError(AduanMYError):
    """Raised when a domain operation cannot preserve its invariants."""


class InvalidStateTransitionError(DomainError):
    """Raised when a case attempts a prohibited status transition."""


class CitationResolutionError(DomainError):
    """Raised when a citation cannot be resolved to retrieved material."""


class MissingClaimCitationError(CitationResolutionError):
    """Raised when a generated procedural/legal claim has no citation."""


class InvalidCitationTokenError(CitationResolutionError):
    """Raised when a generated citation is not an AduanMY citation token."""


class UnsuppliedCitationError(CitationResolutionError):
    """Raised when a citation token does not map to supplied model context."""


class UnsafeGeneratedLabelError(DomainError):
    """Raised when generated output labels itself as legal advice."""


class ManifestError(AduanMYError):
    """Raised when an official-source manifest is unreadable or invalid."""


class SourcePathError(AduanMYError):
    """Raised when a source path escapes its reviewed manifest directory."""


class IngestionWriteError(AduanMYError):
    """Raised when an ingestion artifact cannot be written safely."""


class RetrievalError(AduanMYError):
    """Base class for controlled embedding and vector-index failures."""


class EmbeddingError(RetrievalError):
    """Raised when local embedding generation fails validation or execution."""


class VectorIndexError(RetrievalError):
    """Raised when the local vector index cannot satisfy its contract."""


class EmbeddingDimensionMismatchError(VectorIndexError):
    """Raised when model and collection dimensions are incompatible."""


class ChunkFileError(RetrievalError):
    """Raised when an ingestion JSONL artifact is malformed or inconsistent."""


class EvaluationFileError(RetrievalError):
    """Raised when an evaluation dataset, threshold, or report file is invalid."""


class LanguageModelError(AduanMYError):
    """Base class for controlled language-model boundary failures."""


class LanguageModelTimeoutError(LanguageModelError):
    """Raised when the configured provider request deadline is exceeded."""


class LanguageModelProviderError(LanguageModelError):
    """Raised when a provider rejects or cannot complete a request."""


class MalformedLanguageModelOutputError(LanguageModelError):
    """Raised when structured output remains invalid after the one allowed repair."""


class WorkflowResumeError(AduanMYError):
    """Raised when a durable thread cannot safely accept a resume command."""
