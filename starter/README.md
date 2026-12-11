# Building a Real-Time Financial News Sentiment Service

## Project Overview

This project operationalises a pre-trained **FinBERT financial sentiment
classifier** as an end-to-end MLOps service. It covers data versioning,
model evaluation and registration, REST API inference, containerisation,
automated quality checks, and production monitoring.

The service classifies financial text as **positive**, **negative**, or
**neutral**. FastAPI provides single and batch inference, MLflow tracks
evaluation and monitoring runs, DVC defines the data pipeline,
Deepchecks evaluates data and prediction drift, and Prometheus exposes
application metrics.

## Technology Stack

  Area                               Technology
  ---------------------------------- -------------------------------------
  Language                           Python 3.12
  NLP model                          FinBERT / Hugging Face Transformers
  API                                FastAPI, Uvicorn
  Data processing                    Pandas
  Data versioning                    DVC
  Experiment tracking and registry   MLflow
  Model quality checks               Deepchecks
  Metrics                            Prometheus
  Containers                         Docker, Docker Compose
  Tests                              Pytest
  Load testing                       Locust
  CI/CD                              GitHub Actions
  Deployment target                  Amazon ECR and Amazon ECS

## Prerequisites

-   Python 3.12
-   Git
-   Poetry and the dependencies configured by the project
-   Docker and Docker Compose for container execution
-   AWS account and configured permissions for ECR/ECS deployment
-   GitHub repository secrets for AWS deployment

> The course workspace provides the project environment. Follow its
> instructions and do not install dependencies with `pip` unless
> explicitly required.

## Getting Started

### 1. Open the project

In the provided workspace:

``` bash
cd /workspace/code/starter
```

If cloning a separate copy, replace the placeholder with the repository
URL:

``` bash
git clone <YOUR_REPOSITORY_URL>
cd starter
```

### 2. Configure environment variables

Create a local environment file if the project provides `.env.example`:

``` bash
cp .env.example .env
```

Configure the values required by your environment. The local monitoring
run used:

``` env
MODEL_SOURCE=huggingface
MLFLOW_TRACKING_URI=sqlite:///mlflow.db
MLFLOW_EXPERIMENT_NAME=financial_sentiment
API_HOST=localhost
API_PORT=8000
```

Do not commit `.env`, access tokens, or other secrets.

### 3. Start the FastAPI service

From the project directory:

``` bash
poetry run uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Check the health endpoint:

``` bash
curl http://localhost:8000/health
```

Interactive API documentation is available at:

``` text
http://localhost:8000/docs
```

### 4. Start MLflow

For the local MLflow UI, use the tracking configuration appropriate to
your workspace. The project monitoring run used:

``` bash
export MLFLOW_TRACKING_URI="sqlite:///mlflow.db"
export MLFLOW_EXPERIMENT_NAME="financial_sentiment"
```

Start the UI in a separate terminal:

``` bash
poetry run mlflow ui --host 127.0.0.1 --port 5000
```

Open:

``` text
http://localhost:5000
```

If a Docker container must connect to the MLflow server through
`host.docker.internal`, bind the server to `0.0.0.0` and configure the
container's tracking URI accordingly.

## Project Structure

``` text
starter/
├── app/
│   ├── main.py                 # FastAPI service, endpoints and Prometheus metrics
│   └── utils.py                # Model loading and prediction utilities
├── data/
│   ├── raw_stream.csv          # Raw financial text stream
│   └── stream.csv              # Cleaned stream used by monitoring
├── monitoring/
│   └── stream.py               # Streaming inference and MLflow monitoring
├── scripts/
│   ├── evaluate.py             # Model evaluation and MLflow logging
│   ├── promote.py              # Model promotion logic
│   ├── run_deepchecks.py       # Data/property and prediction drift checks
│   └── locustfile.py           # Locust load-test scenarios
├── tests/
│   └── test_api.py             # API tests
├── Dockerfile                  # Container image definition
├── docker-compose.yml          # Local container orchestration
├── dvc.yaml                    # DVC pipeline definition
├── dvc.lock                    # Resolved DVC pipeline state
├── prometheus.yml              # Prometheus scrape configuration
└── README.md
```

The exact data and configuration files available may vary by workspace
checkout. The DVC pipeline also refers to its configured parameters and
data preparation scripts.

## Data Pipeline and Versioning

DVC is used to define and reproduce the data preparation workflow. The
pipeline configuration is in `dvc.yaml`, and the resolved pipeline state
is recorded in `dvc.lock`.

Run the pipeline:

``` bash
poetry run dvc repro
```

Check its status:

``` bash
poetry run dvc status
```

The intended pipeline separates preparation of the model evaluation data
from cleaning of the financial text stream used for monitoring. Input
data, scripts, and parameters should match the declarations in
`dvc.yaml` and `params.yaml`.

## Model Evaluation and MLflow Registry

The evaluation script is:

``` text
scripts/evaluate.py
```

It evaluates the classifier and records model performance in MLflow. The
required classification metrics are:

-   Accuracy
-   Weighted F1 score
-   Weighted precision
-   Weighted recall

Run evaluation:

``` bash
poetry run python scripts/evaluate.py
```

The promotion script is:

``` text
scripts/promote.py
```

It compares the most recent evaluation run's `f1_weighted` metric with
the configured threshold. The production alias should be assigned only
when the threshold is met.

Run promotion:

``` bash
poetry run python scripts/promote.py
```

View experiments and registered models in the MLflow UI at
`http://localhost:5000`.

## FastAPI Inference API

The application is implemented in `app/main.py`. It exposes:

  Endpoint           Method   Purpose
  ------------------ -------- ----------------------------------------
  `/health`          GET      Reports service/model availability
  `/predict`         POST     Predicts sentiment for one text
  `/predict/batch`   POST     Predicts sentiment for a list of texts
  `/metrics`         GET      Exposes Prometheus metrics

Example single prediction:

``` bash
curl -X POST http://localhost:8000/predict \
  -H "Content-Type: application/json" \
  -d '{"text":"Shares plunged after the company cut its profit forecast"}'
```

Example batch prediction:

``` bash
curl -X POST http://localhost:8000/predict/batch \
  -H "Content-Type: application/json" \
  -d '{"texts":["The company reported strong earnings.","The company announced significant financial losses."]}'
```

The prediction response includes the input text, sentiment, confidence,
and measured latency, as implemented by the API schema.

## Testing and Load Testing

Run the API test suite:

``` bash
poetry run pytest tests/ -q
```

**Verified result during project development: 8 tests passed.**

The Locust scenarios are defined in `scripts/locustfile.py`. Run them
against a running API:

``` bash
poetry run locust -f scripts/locustfile.py --host http://localhost:8000
```

## Deepchecks Model Quality Validation

The quality-check script is:

``` text
scripts/run_deepchecks.py
```

Run it with:

``` bash
poetry run python scripts/run_deepchecks.py
```

**Verified Deepchecks run:**

  Check                        Observed score   Threshold Result
  -------------------------- ---------------- ----------- --------
  Sentiment property drift              0.404       0.500 Pass
  Prediction drift                      0.232       0.600 Pass

Both checks passed in the recorded run.

## Containerisation

The application container is defined by `Dockerfile`, and local service
orchestration is described in `docker-compose.yml`.

The course workspace instructions should take precedence. The project
work was carried out in an environment where local Docker builds/Compose
execution may be restricted; do not claim a successful local image build
or container deployment unless you have separately verified it.

When Docker execution is available, the intended commands are:

``` bash
docker build -t finbert-api .
docker compose up --build
```

## CI/CD and AWS Deployment

The intended GitHub Actions workflow path is:

``` text
.github/workflows/ci-cd.yml
```

The pipeline is designed to run on pushes to `main` and to perform code
checks, tests, Deepchecks validation, Docker image publication to Amazon
ECR, and deployment to Amazon ECS.

The AWS resources specified for the deployment are:

-   ECR repository: `finbert-api`
-   ECS cluster: `finbert-cluster`
-   ECS task definition: `finbert-api`
-   ECS service: `finbert-api-service`
-   Security group: `finbert-sg`

Configure the required AWS credentials and region as GitHub repository
secrets:

``` text
AWS_ACCESS_KEY_ID
AWS_SECRET_ACCESS_KEY
AWS_REGION
```

The AWS resources, GitHub workflow, and repository secrets must all be
configured before the deployment can be considered successful. This
README does not imply that an AWS deployment has been completed.

AWS reference: [Deploying an application with Amazon ECS and
Fargate](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/getting-started-fargate.html).

## Production Monitoring

The monitoring implementation combines structured application logging,
Prometheus metrics, and an MLflow monitoring run.

### Prometheus metrics

The FastAPI service exposes `/metrics`. The application instruments
prediction requests by sentiment, prediction latency, prediction errors,
HTTP request activity, and prediction confidence.

The scrape configuration is in `prometheus.yml`.

### Streaming monitoring

The script `monitoring/stream.py` reads financial headlines from
`data/stream.csv`, sends each item to the `/predict` endpoint,
aggregates results into windows, and logs the monitoring metrics to
MLflow.

The recorded monitoring run used:

``` bash
export MLFLOW_TRACKING_URI="sqlite:///mlflow.db"
export MLFLOW_EXPERIMENT_NAME="financial_sentiment"
export API_HOST="localhost"
export API_PORT="8000"

poetry run python monitoring/stream.py
```

The API must be running before the monitoring script is started.

### Verified monitoring results

The completed run processed 444 headlines:

  Metric                            Result
  --------------------------- ------------
  Successful predictions               444
  Failed requests                        0
  Monitoring windows                     9
  Positive predictions                 344
  Negative predictions                  76
  Neutral predictions                   24
  Positive share                    77.48%
  Negative share                    17.12%
  Neutral share                      5.41%
  Average confidence                0.5201
  Average inference latency     215.856 ms
  P50 inference latency         198.379 ms
  P95 inference latency         386.751 ms

The monitoring run completed successfully, and its aggregated metrics
were recorded in MLflow.

## Project Validation Summary

  Component                             Verified result
  ------------------------------------- ----------------------------
  FastAPI application import            Successful
  API tests                             8 passed
  Deepchecks sentiment property drift   Passed
  Deepchecks prediction drift           Passed
  Streaming monitoring                  444 successful predictions
  Failed monitoring requests            0
  Monitoring windows                    9
  MLflow monitoring run                 Completed
  Python syntax checks                  Passed

## Limitations and Future Work

-   Verify all DVC stage dependencies, parameter declarations, and
    outputs against the final committed pipeline.
-   Verify the Dockerfile and Compose configuration in the target
    execution environment.
-   Validate the GitHub Actions workflow and AWS credentials before
    claiming deployment completion.
-   Confirm the Prometheus scrape target matches the Compose API service
    name when running in Docker.
-   Add longer-running monitoring baselines and operational dashboards.
-   Consider additional integration, security, and load testing before
    production use.

## Resources

-   [FinBERT Market Based
    model](https://huggingface.co/baptle/FinBERT_market_based)
-   [Financial Headlines Market Based
    dataset](https://huggingface.co/datasets/baptle/financial_headlines_market_based)
-   [Hugging Face
    Transformers](https://huggingface.co/docs/transformers/pipeline_tutorial)
-   [DVC](https://dvc.org/)
-   [MLflow](https://mlflow.org/)
-   [FastAPI](https://fastapi.tiangolo.com/)
-   [Docker](https://www.docker.com/)
-   [Prometheus](https://prometheus.io/)
-   [Deepchecks](https://deepchecks.com/)
-   [GitHub Actions](https://docs.github.com/en/actions)
-   [Amazon ECR](https://docs.aws.amazon.com/ecr/)
-   [Amazon
    ECS](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/getting-started-fargate.html)

## License

Refer to the license file included with the repository.
