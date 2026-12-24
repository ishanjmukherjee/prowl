"""The model that embeds a visitor's query (see pipeline.projects), named in a
file of its own because the Dockerfile downloads it in a layer that rests on
this file alone: anything else kept here would download it again with every
change."""

QUERY_MODEL = "voyageai/voyage-4-nano"
QUERY_MODEL_REVISION = "433ece5e27a1611e9360dd7134ecaaf79fb3681d"  # pinned: the model ships its own code
