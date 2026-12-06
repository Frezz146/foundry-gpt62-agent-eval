# Names for the model router comparison (post 8), used by deploy-router.sh and teardown.sh
LOCATION="swedencentral"
RG="alex-sc-rg-routereval-dev"
ACCOUNT="alex-sc-ais-routereval-dev"
CAPACITY=500   # thousands of tokens per minute per deployment
TAGS="project=blog-post-8 owner=alex env=dev"
# model:version, deployment name equals model name
BASELINES="gpt-6.1-sol:2026-09-29 gpt-6-luna:2026-09-22"
ROUTER_VERSION="2025-11-18"
# deployment name is router-<mode>
ROUTER_MODES="balanced cost"
