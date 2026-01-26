$region = "ItalyNorth"
$rg = "ACA-EH-Scaling-RG"
$rnd = "5138" #Get-Random -Maximum 10000
$eventHubNamespace = "demo$rnd-ehn"
$eventHubName = "EventHub1"
$consumerGroupName = "ConsumerGroup1"
# Create Resource Group
az group create --name $rg --location $region


# Create EventHub namespace
az eventhubs namespace create --name $eventHubNamespace `
                              --resource-group $rg `
                              --location $region `
                              --sku Standard

# Create EventHub
az eventhubs eventhub create --name $eventHubName `
                             --namespace-name $eventHubNamespace `
                             --resource-group $rg `
                             --partition-count 10

# Create ConsumerGroup
az eventhubs eventhub consumer-group create --eventhub-name $eventHubName `
                                            --name $consumerGroupName `
                                            --namespace-name $eventHubNamespace `
                                            --resource-group $rg

################
# create a storage account for the checkpointing
$storageAccountName = "demoehscaling$rnd"
az storage account create --name $storageAccountName `
                          --resource-group $rg `
                          --location $region `
                          --sku Standard_LRS
#blob
$containerName = "ehcheckpoints"
az storage container create --name $containerName `
                            --account-name $storageAccountName

################
# create an azure container app
$acaEnvName = "aca-eh-scaling-env"
$acaAppName = "eh-scaling-app"
az containerapp env create --name $acaEnvName `
                            --resource-group $rg `
                            --location $region


az containerapp create --name $acaAppName `
                       --resource-group $rg `
                          --environment $acaEnvName `
                            --image ghcr.io/marcelloraffaele/eh-consumer:main `
                            --cpu 0.5 `
                            --memory 1.0Gi `
                            --min-replicas 0 `
                            --max-replicas 3 `
                            --ingress 'external' `
                            --target-port 8080
# To enable scaling based on EventHub length, uncomment below lines and provide the right values
#                            --scale-rule eventhub `
#                            --scale-rule-metadata eventHubNamespace=$eventHubNamespace `
#                            --scale-rule-metadata eventHubName=$eventHubName `
#                            --scale-rule-metadata consumerGroup=$consumerGroupName `
#                            --scale-rule-metadata lagThreshold=100 `
#                            --scale-rule-metadata activationLagThreshold=50 `
#                            --scale-rule-metadata authSecretRef=eventhub-secret
# Create secret for EventHub authentication
#az containerapp secret set --name eh-producer-app `
#                             --resource-group $rg `
#                             --secrets eventhub-secret="<YOUR_EVENTHUB_CONNECTION_STRING>"
# To check scaling status
