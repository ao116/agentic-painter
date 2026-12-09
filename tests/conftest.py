"""Keep LiteLLM's model metadata lookup offline during test collection."""

import os

os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
