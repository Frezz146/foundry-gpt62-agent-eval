#!/usr/bin/env bash
# Creates one Foundry (AIServices) resource with a baseline model and one model router
# deployment per routing mode. Pay per token, no base fee. Writes FOUNDRY_OPENAI_BASE_URL to .env.
set -euo pipefail
cd "$(dirname "$0")/.."
source deploy/router-config.sh

az account show --query "{subscription:name, tenantDefault:isDefault}" -o table

az group create -n "$RG" -l "$LOCATION" --tags $TAGS -o none
az cognitiveservices account create -n "$ACCOUNT" -g "$RG" -l "$LOCATION" \
  --kind AIServices --sku S0 --custom-domain "$ACCOUNT" --tags $TAGS --yes -o none
scope=$(az cognitiveservices account show -n "$ACCOUNT" -g "$RG" --query id -o tsv)

for entry in $BASELINES; do
  model="${entry%%:*}"; version="${entry##*:}"
  echo "Deploying $model ($version)"
  az cognitiveservices account deployment create -n "$ACCOUNT" -g "$RG" \
    --deployment-name "$model" --model-name "$model" --model-version "$version" \
    --model-format OpenAI --sku-name GlobalStandard --sku-capacity "$CAPACITY" -o none
done

# The routing mode is only documented for the REST API, not for the az deployment command.
for mode in $ROUTER_MODES; do
  echo "Deploying router-$mode ($ROUTER_VERSION)"
  az rest --method put -o none \
    --url "https://management.azure.com$scope/deployments/router-$mode?api-version=2025-10-01-preview" \
    --body "{\"sku\": {\"name\": \"GlobalStandard\", \"capacity\": $CAPACITY}, \"properties\": {\"model\": {\"format\": \"OpenAI\", \"name\": \"model-router\", \"version\": \"$ROUTER_VERSION\"}, \"routing\": {\"mode\": \"$mode\"}}}"
done

me=$(az ad signed-in-user show --query id -o tsv)
az role assignment create --assignee-object-id "$me" --assignee-principal-type User \
  --role "Foundry User" --scope "$scope" -o none

echo "FOUNDRY_OPENAI_BASE_URL=https://$ACCOUNT.openai.azure.com/openai/v1/" > .env
az rest --method get --url "https://management.azure.com$scope/deployments?api-version=2025-10-01-preview" \
  --query "value[].{name:name, version:properties.model.version, mode:properties.routing.mode, sku:sku.name, state:properties.provisioningState}" -o table
echo "Role assignments and routing modes can take a few minutes to apply."
