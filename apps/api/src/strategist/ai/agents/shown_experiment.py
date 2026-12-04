from pydantic import BaseModel, ConfigDict


class ShownExperiment(BaseModel):
    """Another site's experiment a catalog read of this pass showed. It binds nothing."""

    model_config = ConfigDict(frozen=True)

    site_id: str
    dataset_id: str
