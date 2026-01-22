# ACA-EventHubScaling
This project is a demo for Azure Container App scaling with EventHub


## Run locally

create and activate a virtual environment.
```bash
python -m venv venv
venv\Scripts\activate
``` 

### producer

```bash
pip install -r producer/requirements.txt
py producer/app.py


# Build the producer image locally
docker build -t producer:v1 .
# Run the producer container locally
docker run --rm --env-file .env -p 8080:8080 producer:v1 

```