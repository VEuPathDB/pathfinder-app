from pydantic import BaseModel, ConfigDict, Field


class ShownExperiment(BaseModel):
    """Another site's experiment a catalog read of this pass showed. It binds nothing."""

    model_config = ConfigDict(frozen=True)

    site_id: str
    dataset_id: str
    # The searches it feeds that the thread's own site does not publish.
    searches_only_there: list[str] = Field(default_factory=list)
