import json
import os
import time
from datetime import datetime
import boto3

sqs = boto3.client(
    "sqs",
    endpoint_url="http://localhost:9324",
    region_name="us-east-1",
    aws_access_key_id="x",
    aws_secret_access_key="x",
)

url = sqs.get_queue_url(QueueName="guias")["QueueUrl"]
pid = os.getpid()


def processar(pedido):
    if "requisicaoId" not in pedido:
        raise ValueError("mensagem sem requisicaoId")
    time.sleep(0.3)  # Simula tempo de processamento para evidenciar a divisao de carga
    agora = datetime.now().strftime("%H:%M:%S")
    print(f"[{agora}] PID={pid} | guia G-{pedido['requisicaoId']} | {pedido.get('hospital')}")


print(f"Consumidor iniciado (PID={pid}). Aguardando mensagens...")

try:
    while True:
        resp = sqs.receive_message(
            QueueUrl=url,
            MaxNumberOfMessages=10,
            WaitTimeSeconds=10,
            MessageSystemAttributeNames=["ApproximateReceiveCount"],
        )
        for m in resp.get("Messages", []):
            try:
                processar(json.loads(m["Body"]))
                sqs.delete_message(QueueUrl=url, ReceiptHandle=m["ReceiptHandle"])
            except Exception as e:
                agora = datetime.now().strftime("%H:%M:%S")
                tentativas = m.get("Attributes", {}).get("ApproximateReceiveCount", "?")
                print(
                    f"[{agora}] PID={pid} | falhou; volta para a fila: {e} "
                    f"| ApproximateReceiveCount={tentativas}"
                )
except KeyboardInterrupt:
    print(f"\nConsumidor (PID={pid}) encerrado.")
