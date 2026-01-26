$RESOURCE_GROUP = "ACA-EH-Scaling-RG"
$APPLICATION_NAME = "eh-scaling-app"

az containerapp show --name $APPLICATION_NAME --resource-group $RESOURCE_GROUP -o yaml > containerapp.yaml

az containerapp update --name $APPLICATION_NAME --resource-group $RESOURCE_GROUP `
    --yaml containerapp.yaml