import boto3

sqs = boto3.client(
    "sqs",
    endpoint_url="http://localhost:9324",
    region_name="us-east-1",
    aws_access_key_id="x",
    aws_secret_access_key="x",
)

resp = sqs.create_queue(
    QueueName="guias",
    Attributes={"VisibilityTimeout": "15"},
)
print("Fila criada com sucesso:")
print("QueueUrl:", resp["QueueUrl"])
